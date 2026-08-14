from __future__ import annotations

import socket
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from whisper_subtitle.util.process import hidden_window_creationflags


class LocalRuntimeError(RuntimeError):
    pass


class LocalLlamaServer:
    def __init__(self, executable: Path, model: Path, port: int, process: subprocess.Popen[str] | None = None) -> None:
        self.executable, self.model, self.port, self.process = executable, model, port, process

    def start(self, timeout: float = 60.0) -> None:
        if self.process and self.process.poll() is None:
            return
        if not self.model.is_file() or not self.executable.is_file():
            raise LocalRuntimeError("llama-server executable or model is missing")
        self.process = subprocess.Popen([str(self.executable), "--model", str(self.model), "--host", "127.0.0.1",
                                         "--port", str(self.port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        text=True, creationflags=hidden_window_creationflags())
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise LocalRuntimeError(f"llama-server exited with code {self.process.returncode}")
            try:
                response = httpx.get(f"http://127.0.0.1:{self.port}/health", timeout=1.0)
                if response.is_success:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(0.25)
        self.stop()
        raise LocalRuntimeError("llama-server did not become healthy before timeout")

    def stop(self) -> None:
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        self.process = None

    @staticmethod
    def available_port() -> int:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1", 0))
            return int(listener.getsockname()[1])

    @staticmethod
    def validate_local_url(url: str) -> None:
        parts = urlsplit(url)
        if parts.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise LocalRuntimeError("local runtime must bind to loopback")
