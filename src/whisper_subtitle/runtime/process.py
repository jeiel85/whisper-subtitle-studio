from __future__ import annotations

from pathlib import Path
import subprocess
from urllib.parse import urlsplit


class LocalRuntimeError(RuntimeError):
    pass


class LocalLlamaServer:
    def __init__(self, executable: Path, model: Path, port: int, process: subprocess.Popen[str] | None = None) -> None:
        self.executable, self.model, self.port, self.process = executable, model, port, process

    def start(self) -> None:
        if self.process and self.process.poll() is None:
            return
        if not self.model.is_file() or not self.executable.is_file():
            raise LocalRuntimeError("llama-server executable or model is missing")
        self.process = subprocess.Popen([str(self.executable), "--model", str(self.model), "--host", "127.0.0.1",
                                         "--port", str(self.port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        text=True)

    def stop(self) -> None:
        if self.process and self.process.poll() is None:
            self.process.terminate()
            self.process.wait(timeout=10)
        self.process = None

    @staticmethod
    def validate_local_url(url: str) -> None:
        parts = urlsplit(url)
        if parts.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise LocalRuntimeError("local runtime must bind to loopback")

