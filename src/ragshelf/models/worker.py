"""Bounded JSON RPC to an owned local subprocess; never touches other processes."""

import json
from queue import Empty, Queue
import subprocess
import sys
from threading import Thread
import time


class LocalWorker:
    def __init__(self, module: str, *, timeout: float = 180):
        if timeout <= 0:
            raise ValueError("Worker timeout must be positive")
        self.timeout = timeout
        self._responses = Queue()
        self._sender = None
        self._process = subprocess.Popen(
            [sys.executable, "-X", "utf8", "-m", module], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self._reader = Thread(target=self._read, daemon=True, name="ragshelf-model-reader")
        self._reader.start()

    def _read(self):
        try:
            for line in self._process.stdout:
                self._responses.put(line)
        finally:
            self._responses.put(None)

    def request(self, value):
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
                raise RuntimeError("Local model worker exited unexpectedly")
            response = json.loads(response)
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
            self._reader.join(timeout=5)
            if self._reader.is_alive():
                raise RuntimeError("Local model worker reader did not stop")

    def close(self):
        process = self._process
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
