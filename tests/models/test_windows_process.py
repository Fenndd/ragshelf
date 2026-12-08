"""CPU-only checks of Windows creation-time ownership and failure cleanup."""

import ctypes as C
from ctypes import wintypes as W
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

pytestmark = pytest.mark.skipif(os.name != 'nt', reason='Windows job boundary')

if os.name == 'nt':
    from ragshelf.models import windows_process as native


def open_process(pid):
    function = native._declare('OpenProcess', [W.DWORD, W.BOOL, W.DWORD], W.HANDLE)
    return native._check(function(0x100000 | 0x1000, False, pid))


def assert_stopped(handle):
    assert native.Wait(handle, 5000) == 0


def wait_file(path):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            return json.loads(path.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            time.sleep(.02)
    pytest.fail('synthetic process did not publish ready file')


def test_venv_imports_unicode_and_argument_quoting():
    arguments = ['', 'a b', 'a"b', 'trailing slash \\', 'Русский текст', '\\"']
    command = [sys.executable, '-X', 'utf8', '-c', 'import json,sys,ragshelf; print(json.dumps([sys.prefix,sys.argv[1:]],ensure_ascii=False),flush=True)'] + arguments
    process = native.WindowsProcess(command)
    try:
        prefix, actual = json.loads(process.stdout.readline())
        assert Path(prefix) == Path(sys.prefix)
        assert actual == arguments
        assert process.wait(timeout=10) == 0
    finally:
        process.terminate()
        process.stdin.close()
        process.stdout.close()
        process.dispose()
    process.dispose()


def tree_code(path):
    # Child/grandchild keep standard pipes open. The root may exit before them.
    grandchild = 'import time; time.sleep(120)'
    child = ('import subprocess,sys,time,json,pathlib; '
             f'p=subprocess.Popen([sys.executable,"-c",{grandchild!r}]); '
             f'pathlib.Path({str(path)!r}).write_text(json.dumps([__import__("os").getpid(),p.pid])); '
             'time.sleep(120)')
    return f'import subprocess,sys,time; subprocess.Popen([sys.executable,"-c",{child!r}]); time.sleep(120)'


def test_immediate_descendants_job_membership_root_exit_and_unrelated_sentinel(tmp_path):
    ready = tmp_path / 'ready.json'
    sentinel = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'],
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    process = native.WindowsProcess([sys.executable, '-c', tree_code(ready)])
    handles = []
    try:
        pids = wait_file(ready)
        handles = [open_process(pid) for pid in pids]
        membership = native._declare('IsProcessInJob', [W.HANDLE, W.HANDLE, C.POINTER(W.BOOL)])
        for handle in [process._handle] + handles:
            answer = W.BOOL()
            native._check(membership(handle, process._job, C.byref(answer)))
            assert answer.value
        # Kill only the known root, leaving descendant handles observable.
        terminate = native._declare('TerminateProcess', [W.HANDLE, W.UINT])
        native._check(terminate(process._handle, 1))
        process.wait(timeout=5)
        process.terminate()  # Must drain even though root has already exited.
        assert process.active_count() == 0
        for handle in handles:
            assert_stopped(handle)
        assert sentinel.poll() is None
    finally:
        process.terminate()
        process.stdin.close()
        process.stdout.close()
        process.dispose()
        for handle in handles:
            native.CloseHandle(handle)
        sentinel.terminate()
        sentinel.wait(timeout=5)


def test_supervised_parent_crash_closes_noninherited_job(tmp_path):
    ready = tmp_path / 'ready.json'
    owner_ready = tmp_path / 'owner.json'
    source = str(Path(__file__).resolve().parents[2] / 'src')
    owner_code = (f'import sys,time,json,pathlib; sys.path.insert(0,{source!r}); '
                  'from ragshelf.models.windows_process import WindowsProcess; '
                  f'p=WindowsProcess([sys.executable,"-c",{tree_code(ready)!r}]); '
                  f'pathlib.Path({str(owner_ready)!r}).write_text(json.dumps([p.pid])); time.sleep(120)')
    # Base interpreter avoids relying on the venv launcher's own cleanup job.
    owner = subprocess.Popen([sys._base_executable, '-c', owner_code],
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    handles = []
    try:
        root = wait_file(owner_ready)[0]
        pids = wait_file(ready)
        handles = [open_process(pid) for pid in [root] + pids]
        owner.kill()
        owner.wait(timeout=5)
        for handle in handles:
            assert_stopped(handle)
    finally:
        if owner.poll() is None:
            owner.kill()
            owner.wait(timeout=5)
        for handle in handles:
            native.CloseHandle(handle)


@pytest.mark.parametrize('api', ['CreateJob', 'SetJob', 'CreatePipe', 'SetHandle', 'CreateFile',
                                'InitializeAttributes', 'UpdateAttribute', 'CreateProcess'])
def test_failed_creation_closes_handles_without_fallback(api, monkeypatch):
    count = native._declare('GetProcessHandleCount', [W.HANDLE, C.POINTER(W.DWORD)])
    def handles():
        result = W.DWORD()
        native._check(count(W.HANDLE(-1), C.byref(result)))
        return result.value
    before = handles()
    monkeypatch.setattr(subprocess, 'Popen', lambda *args, **kwargs: pytest.fail('no fallback allowed'))
    def fail(*args):
        C.set_last_error(5)
        return 0
    monkeypatch.setattr(native, api, fail)
    for _ in range(3):
        with pytest.raises(OSError):
            native.WindowsProcess([sys.executable, '-c', 'pass'])
    assert handles() == before


def test_post_creation_stream_failure_and_reader_start_failure_cleanup(monkeypatch):
    original_process = native.WindowsProcess
    original_fdopen = native.os.fdopen
    def fail_stream(*args, **kwargs):
        raise OSError('synthetic stream construction failure')
    monkeypatch.setattr(native.os, 'fdopen', fail_stream)
    with pytest.raises(OSError, match='synthetic'):
        original_process([sys.executable, '-c', 'import time; time.sleep(120)'])
    monkeypatch.setattr(native.os, 'fdopen', original_fdopen)
    processes = []
    def factory(*args, **kwargs):
        process = original_process(*args, **kwargs)
        processes.append(process)
        return process
    monkeypatch.setattr(native, 'WindowsProcess', factory)
    def fail_start(*args, **kwargs):
        raise RuntimeError('synthetic thread start failure')
    monkeypatch.setattr('ragshelf.models.worker.Thread.start', fail_start)
    from ragshelf.models.worker import LocalWorker
    with pytest.raises(RuntimeError, match='synthetic'):
        LocalWorker('synthetic_unused_module')
    assert processes[0].poll() is not None
    assert processes[0]._job is None
    assert processes[0].stdin.closed and processes[0].stdout.closed


def test_real_creation_failure_releases_facade_registry(monkeypatch):
    from ragshelf.models import claim, release
    from ragshelf.retrieve.rerank import Qwen3Reranker
    monkeypatch.setattr(native, 'CreateProcess', lambda *args: 0)
    for _ in range(2):
        with pytest.raises(OSError):
            Qwen3Reranker().load()
        owner = object()
        claim(owner)
        release(owner)


def test_constructor_cleanup_failure_keeps_job_and_facade_claim_until_retry(monkeypatch):
    from ragshelf.models import claim, release
    from ragshelf.retrieve.rerank import Qwen3Reranker
    real_fdopen, real_terminate = native.os.fdopen, native.TerminateJob
    monkeypatch.setattr(native.os, 'fdopen', lambda *args, **kwargs: (_ for _ in ()).throw(OSError('stream')))
    monkeypatch.setattr(native, 'TerminateJob', lambda *args: 0)
    scorer = Qwen3Reranker()
    try:
        with pytest.raises(OSError):
            scorer.load()
        assert scorer._worker is not None and scorer._worker._process._job is not None
        with pytest.raises(RuntimeError, match='Unload'):
            claim(object())
    finally:
        monkeypatch.setattr(native.os, 'fdopen', real_fdopen)
        monkeypatch.setattr(native, 'TerminateJob', real_terminate)
        scorer.unload()
    owner = object()
    claim(owner)
    release(owner)


def test_server_unload_drains_job_after_root_exit(tmp_path):
    from ragshelf.config import Settings
    from ragshelf.models import claim
    from ragshelf.models.llama_server import LocalServer
    ready = tmp_path / 'ready.json'
    process = native.WindowsProcess([sys.executable, '-c', tree_code(ready)], pipe_stdio=False)
    server = LocalServer(Settings())
    handles = []
    try:
        handles = [open_process(pid) for pid in wait_file(ready)]
        terminate = native._declare('TerminateProcess', [W.HANDLE, W.UINT])
        native._check(terminate(process._handle, 1))
        process.wait(timeout=5)
        server._process = process
        claim(server)
        server.unload()
        assert server._process is None and process._job is None
        for handle in handles:
            assert_stopped(handle)
    finally:
        server.unload()
        process.dispose()
        for handle in handles:
            native.CloseHandle(handle)


@pytest.mark.parametrize('value,message', [('hang', 'timed out'), ('malformed', 'communication failed')])
def test_localworker_timeout_and_malformed_response_drain_descendants(tmp_path, monkeypatch, value, message):
    from ragshelf.models.worker import LocalWorker
    ready = tmp_path / 'ready.json'
    # Use a simpler RPC root: spawn a persistent tree, then read one request.
    child = (f'import os,json,pathlib,time; pathlib.Path({str(ready)!r}).write_text(json.dumps([os.getpid()])); '
             'time.sleep(120)')
    (tmp_path / 'job_fixture.py').write_text(
        f'import subprocess,sys,time; subprocess.Popen([sys.executable,"-c",{child!r}])\n'
        # Do not start a synchronous stdin read while the child is initializing
        # the same inherited Windows pipe handle.
        f'import pathlib\nwhile not pathlib.Path({str(ready)!r}).exists(): time.sleep(.01)\n'
        'import json\nfor line in sys.stdin:\n'
        '    if json.loads(line)=="hang": time.sleep(120)\n'
        '    print("[]",flush=True)\n')
    monkeypatch.setenv('PYTHONPATH', str(tmp_path))
    worker = LocalWorker('job_fixture', timeout=1)
    handles = []
    try:
        pids = wait_file(ready)
        handles = [open_process(pid) for pid in pids]
        with pytest.raises(RuntimeError, match=message):
            worker.request(value)
        assert worker._process.active_count() == 0
        for handle in handles:
            assert_stopped(handle)
    finally:
        worker.close()
        for handle in handles:
            native.CloseHandle(handle)
