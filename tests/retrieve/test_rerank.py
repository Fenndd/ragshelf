import subprocess
import time

import pytest

from fakes import FakeReranker
from ragshelf.models import claim, release
from ragshelf.models.llama_server import LocalServer, ModelLifecycle
from ragshelf.retrieve.rerank import Qwen3Reranker, rerank


PASSAGES = [
    "The Roman Empire built roads and aqueducts. Its capital was Rome.",
    "Photosynthesis converts sunlight into chemical energy in plants. Chlorophyll absorbs light and plants release oxygen.",
    "Bread is baked from flour, water and yeast. Dough rises during fermentation.",
]
QUERY = "How do plants convert sunlight into energy?"


def test_fake_ordering_top_n_and_stable_ties():
    result = rerank("plants sunlight", ["bread", "plants sunlight", "plants", "sunlight"], FakeReranker(), top_n=3)
    assert [(item.index, item.score) for item in result] == [(1, 1.), (2, .5), (3, .5)]
    assert rerank("plants", [], FakeReranker(), top_n=1) == []
    with pytest.raises(ValueError):
        rerank("plants", ["plants"], FakeReranker(), top_n=0)


@pytest.mark.parametrize("scores", [[.2], [float('nan'), .3], [1.01, .3], [-.1, .2]])
def test_invalid_scores_rejected(scores):
    class Bad:
        def score(self, *args):
            return scores
    with pytest.raises(ValueError):
        rerank("query", ["a", "b"], Bad(), top_n=2)


def test_lifecycle_releases_before_load_and_retries_failed_cleanup():
    events = []
    class Model:
        fail = False
        def load(self):
            events.append(('load', self))
        def unload(self):
            events.append(('unload', self))
            if self.fail:
                raise RuntimeError('cleanup')
    first, second = Model(), Model()
    manager = ModelLifecycle()
    manager.use(first)
    manager.use(first)
    first.fail = True
    with pytest.raises(RuntimeError):
        manager.use(second)
    assert manager.active is first and ('load', second) not in events
    first.fail = False
    manager.use(second)
    manager.close()
    assert events[-3:] == [('unload', first), ('load', second), ('unload', second)]


def test_facade_ownership_cpu_failure_cleanup_and_reload(monkeypatch):
    instances = []
    class Worker:
        fail = False
        fail_close = False
        def __init__(self, module):
            instances.append(self)
        def request(self, value):
            if self.fail:
                raise RuntimeError('synthetic')
            return {'dtype': 'torch.bfloat16'} if value['operation'] == 'load' else [.8] * len(value['passages'])
        def close(self):
            if self.fail_close:
                raise RuntimeError('cleanup')
    monkeypatch.setattr('ragshelf.models.worker.LocalWorker', Worker)
    gpu, cpu, other = Qwen3Reranker(), Qwen3Reranker(device='cpu'), Qwen3Reranker()
    try:
        gpu.load()
        gpu.load()
        cpu.load()  # CPU must not claim GPU ownership.
        assert cpu.score('x', ['a']) == [.8]
        with pytest.raises(RuntimeError, match='Unload'):
            other.load()
        gpu._worker.fail_close = True
        with pytest.raises(RuntimeError, match='cleanup'):
            gpu.unload()
        with pytest.raises(RuntimeError, match='Unload'):
            other.load()
        gpu._worker.fail_close = False
        gpu._worker.fail = True
        with pytest.raises(RuntimeError, match='synthetic'):
            gpu.score('x', ['a'])
        other.load()
        assert other.dtype == 'torch.bfloat16'
    finally:
        gpu.unload()
        cpu.unload()
        other.unload()


def test_cpu_embedder_does_not_claim_gpu(monkeypatch):
    from ragshelf.embed import HarrierEmbedder
    class Worker:
        def __init__(self, module):
            pass
        def request(self, value):
            return {'dimension': 2, 'max_tokens': 100, 'dtype': 'torch.bfloat16'}
        def close(self):
            pass
    monkeypatch.setattr('ragshelf.models.worker.LocalWorker', Worker)
    owner = object()
    cpu = HarrierEmbedder(device='cpu')
    claim(owner)
    try:
        cpu.load()
        cpu.unload()
        with pytest.raises(RuntimeError, match='Unload'):
            claim(object())
    finally:
        cpu.unload()
        release(owner)


def test_local_server_rejects_occupied_port_without_launching(monkeypatch):
    import socket
    from ragshelf.config import Settings
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        listener.listen()
        port = listener.getsockname()[1]
        server = LocalServer(Settings(llm={'local': {'base_url': f'http://127.0.0.1:{port}/v1'}}))
        monkeypatch.setattr(subprocess, 'Popen', lambda *args, **kwargs: pytest.fail('must not launch'))
        with pytest.raises(RuntimeError, match='occupied'):
            server.load()
        server.unload()


def test_local_server_start_failure_stops_only_owned_child_and_releases(monkeypatch):
    import socket
    from ragshelf.config import Settings
    processes = []
    class Process:
        code = None
        def __init__(self, args, **kwargs):
            assert '--parallel' in args
            processes.append(self)
        def poll(self):
            return self.code
        def terminate(self):
            self.code = 1
        def wait(self, timeout):
            return self.code
    monkeypatch.setattr(subprocess, 'Popen', Process)
    import os
    if os.name == 'nt':
        monkeypatch.setattr('ragshelf.models.windows_process.WindowsProcess', Process)
    monkeypatch.setattr(socket.socket, 'connect_ex', lambda *args: 1)
    monkeypatch.setattr('requests.Session.get', lambda *args, **kwargs: type('Response', (), {'status_code': 503})())
    server = LocalServer(Settings(), startup_timeout=.01)
    for _ in range(2):
        with pytest.raises(RuntimeError, match='timed out'):
            server.load()
    assert len(processes) == 2 and all(p.poll() == 1 for p in processes)
    assert server._process is None


@pytest.mark.slow
def test_real_qwen_relevance_and_raw_context_release():
    from ragshelf.config import apply_environment, load_settings
    apply_environment(load_settings())
    def memory():
        return int(subprocess.check_output(['nvidia-smi', '--query-gpu=memory.used',
                   '--format=csv,noheader,nounits'], text=True).strip().splitlines()[0])
    baseline = memory()
    scorer = Qwen3Reranker(batch_size=3)
    try:
        scorer.load()
        assert scorer.dtype == 'torch.bfloat16'
        result = rerank(QUERY, PASSAGES, scorer, top_n=3)
        assert result[0].index == 1
        assert all(0 <= item.score <= 1 for item in result)
        assert result[0].score > result[1].score
    finally:
        scorer.unload()
    for _ in range(20):
        after = memory()
        if abs(after - baseline) <= 100:
            break
        time.sleep(.25)
    assert abs(after - baseline) <= 100
