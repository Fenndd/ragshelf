"""CPU-only acquisition-failure regressions; no model, GPU, or sampler runs."""

from types import SimpleNamespace

import pytest

from ragshelf.models import benchmark


@pytest.fixture
def harness(monkeypatch, tmp_path):
    events = []
    class Model:
        def __init__(self, *args, **kwargs):
            pass
        def load(self):
            pytest.fail('must fail before loading a model')
        def unload(self):
            events.append('unload')
    class Manager:
        def close(self):
            events.append('manager-close')
    class Tokenizer:
        @classmethod
        def from_file(cls, path):
            return cls()
        def encode(self, *args, **kwargs):
            return SimpleNamespace(ids=[1] * 500)
        def decode(self, ids):
            return 'synthetic passage'
    class Sampler:
        returncode = None
        def __init__(self, *args, **kwargs):
            events.append('sampler-start')
        def wait(self, timeout):
            assert (tmp_path / 'stop').exists()
            events.append('sampler-wait')
            self.returncode = 0
        def terminate(self):
            events.append('sampler-terminate')
        def kill(self):
            events.append('sampler-kill')
    monkeypatch.setattr(benchmark, 'LocalServer', Model)
    monkeypatch.setattr(benchmark, 'HarrierEmbedder', Model)
    monkeypatch.setattr(benchmark, 'Qwen3Reranker', Model)
    monkeypatch.setattr(benchmark, 'ModelLifecycle', Manager)
    monkeypatch.setattr(benchmark, 'create_chat_client', lambda settings: object())
    monkeypatch.setattr(benchmark, 'apply_environment', lambda settings: None)
    monkeypatch.setattr(benchmark.subprocess, 'Popen', Sampler)
    monkeypatch.setattr('tokenizers.Tokenizer', Tokenizer)
    return SimpleNamespace(events=events, tokenizer=Tokenizer, sampler=Sampler)


@pytest.mark.parametrize('operation', ['from_file', 'encode', 'decode'])
def test_fixture_failure_acquires_no_sampler_or_thread(harness, monkeypatch, tmp_path, operation):
    error = ValueError('synthetic tokenizer failure')
    def fail(*args, **kwargs):
        raise error
    monkeypatch.setattr(harness.tokenizer, operation, fail)
    monkeypatch.setattr(benchmark, 'Thread', lambda *args, **kwargs: pytest.fail('no thread before fixtures'))
    with pytest.raises(ValueError) as caught:
        benchmark.run('restart', tmp_path)
    assert caught.value is error
    assert harness.events == []


@pytest.mark.parametrize('stage', ['sampler', 'thread-constructor', 'thread-start', 'thread-partial-start'])
def test_startup_failure_stops_every_acquired_resource(harness, monkeypatch, tmp_path, stage):
    error = RuntimeError('synthetic startup failure')
    class Thread:
        ident = None
        def __init__(self, *args, **kwargs):
            if stage == 'thread-constructor':
                raise error
        def start(self):
            if stage == 'thread-partial-start':
                self.ident = 123
            raise error
        def join(self, timeout):
            harness.events.append('thread-join')
    if stage == 'sampler':
        def fail(*args, **kwargs):
            raise error
        monkeypatch.setattr(benchmark.subprocess, 'Popen', fail)
    monkeypatch.setattr(benchmark, 'Thread', Thread)
    with pytest.raises(RuntimeError) as caught:
        benchmark.run('restart', tmp_path)
    assert caught.value is error
    assert (tmp_path / 'stop').exists()
    assert 'manager-close' in harness.events and harness.events.count('unload') == 3
    assert ('sampler-wait' in harness.events) is (stage != 'sampler')
    assert ('thread-join' in harness.events) is (stage == 'thread-partial-start')


def test_cleanup_failure_preserves_startup_error_and_still_stops_sampler(harness, monkeypatch, tmp_path):
    error = RuntimeError('synthetic startup failure')
    class Thread:
        ident = None
        def __init__(self, *args, **kwargs):
            pass
        def start(self):
            raise error
    class Scorer:
        def __init__(self, *args, **kwargs):
            pass
        def unload(self):
            raise OSError('synthetic cleanup failure')
    monkeypatch.setattr(benchmark, 'Thread', Thread)
    monkeypatch.setattr(benchmark, 'Qwen3Reranker', Scorer)
    with pytest.raises(RuntimeError) as caught:
        benchmark.run('restart', tmp_path)
    assert caught.value is error
    assert caught.value.__notes__ == ['Benchmark cleanup also failed: OSError']
    assert harness.events[-1] == 'sampler-wait'


def test_unresponsive_sampler_escalates_to_owned_kill(harness, monkeypatch, tmp_path):
    error = RuntimeError('synthetic startup failure')
    class Thread:
        ident = None
        def __init__(self, *args, **kwargs):
            pass
        def start(self):
            raise error
    class Sampler(harness.sampler):
        def wait(self, timeout):
            if 'sampler-kill' not in harness.events:
                raise benchmark.subprocess.TimeoutExpired('synthetic-owned-sampler', timeout)
            super().wait(timeout)
    monkeypatch.setattr(benchmark, 'Thread', Thread)
    monkeypatch.setattr(benchmark.subprocess, 'Popen', Sampler)
    with pytest.raises(RuntimeError) as caught:
        benchmark.run('restart', tmp_path)
    assert caught.value is error
    assert harness.events[-3:] == ['sampler-terminate', 'sampler-kill', 'sampler-wait']
