"""Start/stop only this adapter's llama-server child, with exclusive GPU ownership."""

import socket
import os
import subprocess
from threading import RLock
import time
from urllib.parse import urlsplit

import requests

from ragshelf.models import claim, release


class LocalServer:
    def __init__(self, settings, *, startup_timeout: float = 120):
        url = urlsplit(settings.llm.local.base_url)
        if (url.scheme != "http" or url.hostname != "127.0.0.1" or url.path.rstrip("/") != "/v1"
                or url.username or url.password or url.query or url.fragment):
            raise ValueError("Managed local server requires http://127.0.0.1:<port>/v1")
        if startup_timeout <= 0:
            raise ValueError("startup_timeout must be positive")
        self.settings = settings
        self.port = url.port or 80
        self.startup_timeout = startup_timeout
        self._process = None
        self._lock = RLock()

    def load(self):
        with self._lock:
            if self._process is not None:
                if self._process.poll() is None:
                    return
                self.unload()
            # Refuse to adopt or stop another owner's service.
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", self.port)) == 0:
                    raise RuntimeError("Local server port is occupied; stop it through its owner")
            claim(self)
            try:
                models = self.settings.models
                command = [
                    str(models.llama_server_path), "-m", str(models.local_llm_path),
                    "-ngl", "99", "-fa", "on", "-c", "16384", "--parallel", "1",
                    "-ub", "256", "-b", "1024", "--host", "127.0.0.1", "--port", str(self.port), "--jinja",
                ]
                if os.name == 'nt':
                    from ragshelf.models.windows_process import WindowsProcess
                    self._process = WindowsProcess(command, pipe_stdio=False)
                else:
                    self._process = subprocess.Popen(command, stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                deadline = time.monotonic() + self.startup_timeout
                with requests.Session() as session:
                    session.trust_env = False
                    while time.monotonic() < deadline:
                        if self._process.poll() is not None:
                            raise RuntimeError("Owned local server exited during startup")
                        try:
                            response = session.get(f"http://127.0.0.1:{self.port}/health", timeout=1)
                            if response.status_code == 200:
                                return
                        except requests.RequestException:
                            pass
                        time.sleep(.1)
                raise RuntimeError("Owned local server startup timed out")
            except Exception as error:
                if getattr(error, 'process', None) is not None:
                    self._process = error.process
                self.unload()
                raise

    def unload(self):
        with self._lock:
            process = self._process
            if process is not None and hasattr(process, 'active_count'):
                process.terminate()
                process.dispose()
            elif process is not None and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
            if process is not None and process.poll() is None:
                raise RuntimeError("Owned local server could not be stopped")
            self._process = None
            release(self)


class ModelLifecycle:
    """Sequential transitions retain the old owner if its cleanup fails."""

    def __init__(self):
        self.active = None

    def use(self, model):
        if self.active is model:
            return model
        self.close()
        # Record before loading so even a failed load is cleaned up or retryable.
        self.active = model
        try:
            model.load()
        except Exception:
            self.close()
            raise
        return model

    def close(self):
        if self.active is not None:
            self.active.unload()
            self.active = None
