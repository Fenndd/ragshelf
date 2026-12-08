"""Bounded JSON RPC to an owned local subprocess; never touches other processes."""

import json
import os
from queue import Empty, Queue
import subprocess
import sys
from threading import RLock, Thread
import time


class LocalWorker:
    def __init__(self, module: str, *, timeout: float = 180):
        if timeout <= 0:
            raise ValueError("Worker timeout must be positive")
        self.timeout = timeout
        self._lock = RLock()
        self._responses = Queue()
        self._sender = None
        self._reader = None
        self._startup_failed = False
        command = [sys.executable, "-X", "utf8", "-m", module]
        if os.name == 'nt':
            from ragshelf.models.windows_process import WindowsProcess, WindowsProcessCleanupError
            try:
                self._process = WindowsProcess(command)
            except WindowsProcessCleanupError as error:
                self._process = error.process
                self._startup_failed = True
                error.worker = self
                raise
        else:
            self._process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                             stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
        self._reader = Thread(target=self._read, daemon=True, name="ragshelf-model-reader")
        try:
            self._reader.start()
        except BaseException:
            try:
                self._stop()
            except BaseException as cleanup_error:
                if os.name == 'nt':
                    from ragshelf.models.windows_process import WindowsProcessCleanupError
                    self._startup_failed = True
                    error = WindowsProcessCleanupError(self._process)
                    error.worker = self
                    raise error from cleanup_error
                raise
            self._process.stdin.close()
            self._process.stdout.close()
            if hasattr(self._process, 'dispose'):
                self._process.dispose()
            raise

    def _read(self):
        try:
            for line in self._process.stdout:
                self._responses.put(line)
        finally:
            self._responses.put(None)

    def request(self, value):
        with self._lock:
            return self._request(value)

    def _request(self, value):
        # A nonreading worker can fill stdin's pipe buffer. Keep the write off
        # the caller's thread and budget sending and receiving together.
        deadline = time.monotonic() + self.timeout
        payload = json.dumps(value, ensure_ascii=False, allow_nan=False) + "\n"
        sent = Queue(maxsize=1)

        def send():
            try:
                self._process.stdin.write(payload)
                self._process.stdin.flush()
                sent.put(None)
            except (OSError, ValueError):
                sent.put("communication failed")

        self._sender = Thread(target=send, daemon=True, name="ragshelf-model-sender")
        self._sender.start()
        try:
            error = sent.get(timeout=max(0, deadline - time.monotonic()))
            if error is not None:
                raise OSError(error)
            self._sender.join(timeout=max(0, deadline - time.monotonic()))
            if self._sender.is_alive():
                raise Empty
            response = self._responses.get(timeout=max(0, deadline - time.monotonic()))
            if response is None:
                self._stop()
                self._join_threads()
                raise RuntimeError("Local model worker exited unexpectedly")
            response = json.loads(response)
            if not isinstance(response, dict) or not ('result' in response or 'error' in response):
                raise OSError('Invalid local worker response')
        except Empty:
            # Kill before touching stdin: close() otherwise waits on the blocked
            # writer's buffered-I/O lock. Only this object's child is stopped.
            self._stop()
            self._join_threads()
            raise RuntimeError("Local model worker response timed out") from None
        except (BrokenPipeError, OSError, json.JSONDecodeError):
            self._stop()
            self._join_threads()
            raise RuntimeError("Local model worker communication failed") from None
        if response.get("error") == "input_budget":
            raise ValueError(response["message"])
        if "error" in response:
            raise RuntimeError("Local model worker failed: " + response["error"])
        return response["result"]

    def _stop(self):
        process = self._process
        if hasattr(process, 'active_count'):
            process.terminate()
            return
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)

    def _join_threads(self):
        if self._sender is not None:
            self._sender.join(timeout=5)
            if self._sender.is_alive():
                raise RuntimeError("Local model worker sender did not stop")
        if self._process.poll() is not None:
            if self._reader is not None:
                self._reader.join(timeout=5)
                if self._reader.is_alive():
                    raise RuntimeError("Local model worker reader did not stop")

    def close(self):
        with self._lock:
            self._close()

    def _close(self):
        process = self._process
        if self._startup_failed:
            self._stop()
            for stream in (process.stdin, process.stdout):
                if stream is not None:
                    stream.close()
            process.dispose()
            return
        try:
            if self._sender is not None and self._sender.is_alive():
                self._stop()
                self._join_threads()
            if process.poll() is None:
                # EOF requests orderly model unload and process exit.
                process.stdin.close()
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    self._stop()
        finally:
            if hasattr(process, 'active_count'):
                # The root can exit while descendants retain protocol pipes.
                # Confirm the complete owned job has drained before joining.
                process.terminate()
            # A process that survived termination is an explicit error; never
            # risk blocking on its pipe lock during cleanup.
            if process.poll() is None:
                raise RuntimeError("Local model worker could not be stopped")
            self._join_threads()
            try:
                process.stdin.close()
            except OSError:
                pass
            process.stdout.close()
            if hasattr(process, 'dispose'):
                process.dispose()
