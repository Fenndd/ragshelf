import time

import pytest

from ragshelf.embed import HarrierEmbedder
from ragshelf.models.worker import LocalWorker


@pytest.fixture
def worker_module(tmp_path, monkeypatch):
    (tmp_path / "synthetic_worker.py").write_text('''
import json, sys, time
for line in sys.stdin:
    request = json.loads(line)
    if request == "exit":
        break
    if request == "hang":
        time.sleep(30)
    if request == "delayed":
        time.sleep(0.35)
    print(json.dumps({"result": request}, ensure_ascii=False), flush=True)
    if request == "stop_reading":
        time.sleep(30)
''', encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    return "synthetic_worker"


def test_local_pipe_unicode_and_clean_close(worker_module):
    worker = LocalWorker(worker_module)
    process = worker._process
    try:
        assert worker.request(["Русский текст", "English"]) == ["Русский текст", "English"]
    finally:
        worker.close()
    assert process.poll() == 0
    assert not worker._reader.is_alive()
    worker.close()


@pytest.mark.parametrize("command,message", [("exit", "exited"), ("hang", "timed out")])
def test_dead_and_unresponsive_worker_is_reaped(worker_module, command, message):
    worker = LocalWorker(worker_module, timeout=1)
    try:
        with pytest.raises(RuntimeError, match=message):
            worker.request(command)
    finally:
        worker.close()
    assert worker._process.poll() is not None
    assert not worker._reader.is_alive()
    assert not worker._sender.is_alive()


def test_large_request_to_nonreading_child_times_out_and_reaps(worker_module):
    worker = LocalWorker(worker_module, timeout=1)
    try:
        assert worker.request("stop_reading") == "stop_reading"
        worker.timeout = 0.2
        started = time.monotonic()
        with pytest.raises(RuntimeError, match="timed out"):
            worker.request({"texts": ["x" * (2 * 1024 * 1024)]})
        assert time.monotonic() - started < 5
        assert worker._process.poll() is not None
        assert not worker._sender.is_alive()
        assert not worker._reader.is_alive()
    finally:
        # Production cleanup must handle the blocked pipe; the test does not
        # terminate the child to make close succeed.
        worker.close()


def test_send_and_response_share_one_deadline(worker_module):
    worker = LocalWorker(worker_module, timeout=1)
    try:
        assert worker.request("ready") == "ready"
        original_pipe = worker._process.stdin
        class DelayedPipe:
            def write(self, payload):
                time.sleep(0.35)
                return original_pipe.write(payload)
            def __getattr__(self, name):
                return getattr(original_pipe, name)
        worker._process.stdin = DelayedPipe()
        worker.timeout = 0.5
        # Sending and replying each fit separately, but their combined time
        # exceeds the deadline. Restarting a timer after sending would pass.
        with pytest.raises(RuntimeError, match="timed out"):
            worker.request("delayed")
        assert worker._process.poll() is not None
    finally:
        worker.close()


def test_real_transport_timeout_releases_facade_owner_and_allows_reload(worker_module, monkeypatch):
    workers = []
    def factory(module):
        worker = LocalWorker(worker_module, timeout=1)
        workers.append(worker)
        original_request = worker.request
        def request(value):
            if value["operation"] == "load":
                assert original_request("stop_reading") == "stop_reading"
                worker.timeout = 0.2
                return {"dimension": 2, "max_tokens": 100, "dtype": "torch.bfloat16"}
            return original_request(value)
        worker.request = request
        return worker
    monkeypatch.setattr("ragshelf.models.worker.LocalWorker", factory)
    # A second adapter can claim the registry after the first timed-out encode;
    # each owns a different process and cleanup completes without test-side kill.
    for _ in range(2):
        embedder = HarrierEmbedder()
        embedder.load()
        try:
            started = time.monotonic()
            with pytest.raises(RuntimeError, match="timed out"):
                embedder.embed_passages(["x" * (2 * 1024 * 1024)])
            assert time.monotonic() - started < 5
            assert embedder._worker is None
            assert workers[-1]._process.poll() is not None
            assert not workers[-1]._sender.is_alive()
            assert not workers[-1]._reader.is_alive()
        finally:
            embedder.unload()


def test_facade_failure_cleanup_reload_and_ownership(monkeypatch):
    instances = []
    class FakeWorker:
        def __init__(self, module):
            self.closed = False
            self.fail = False
            instances.append(self)
        def request(self, request):
            if self.fail:
                raise RuntimeError("synthetic worker died")
            if request["operation"] == "load":
                return {"dimension": 2, "max_tokens": 100, "dtype": "torch.bfloat16"}
            return [[1, 0] for _ in request["texts"]]
        def close(self):
            self.closed = True
    monkeypatch.setattr("ragshelf.models.worker.LocalWorker", FakeWorker)
    first, second = HarrierEmbedder(), HarrierEmbedder()
    first.load()
    first.load()
    assert len(instances) == 1
    with pytest.raises(RuntimeError, match="Unload"):
        second.load()
    assert first.embed_passages(["synthetic"]).tolist() == [[1, 0]]
    instances[0].fail = True
    with pytest.raises(RuntimeError, match="died"):
        first.embed_passages(["synthetic"])
    assert instances[0].closed
    with pytest.raises(RuntimeError, match="Load"):
        first.embed_queries(["synthetic"])
    second.load()
    second.unload()
    first.load()
    first.unload()
    assert all(worker.closed for worker in instances)


def test_load_failure_releases_registry(monkeypatch):
    class FailingWorker:
        def __init__(self, module):
            pass
        def request(self, value):
            raise RuntimeError("synthetic load failure")
        def close(self):
            pass
    monkeypatch.setattr("ragshelf.models.worker.LocalWorker", FailingWorker)
    for _ in range(2):
        with pytest.raises(RuntimeError, match="load failure"):
            HarrierEmbedder().load()


def test_cleanup_failure_keeps_owner_until_retry(monkeypatch):
    class Worker:
        fail_close = True
        def __init__(self, module):
            pass
        def request(self, value):
            return {"dimension": 2, "max_tokens": 100, "dtype": "torch.bfloat16"}
        def close(self):
            if self.fail_close:
                raise RuntimeError("synthetic cleanup failure")
    monkeypatch.setattr("ragshelf.models.worker.LocalWorker", Worker)
    first, second = HarrierEmbedder(), HarrierEmbedder()
    first.load()
    try:
        with pytest.raises(RuntimeError, match="cleanup failure"):
            first.unload()
        with pytest.raises(RuntimeError, match="Unload"):
            second.load()
        first._worker.fail_close = False
        first.unload()
        second.load()
        second._worker.fail_close = False
    finally:
        Worker.fail_close = False
        first.unload()
        second.unload()
