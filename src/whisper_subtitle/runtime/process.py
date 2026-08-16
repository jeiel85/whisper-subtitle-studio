from __future__ import annotations

import socket
import subprocess
import tempfile
import time
from pathlib import Path
from typing import TextIO
from urllib.parse import urlsplit

import httpx

from whisper_subtitle.util.process import hidden_window_creationflags


class LocalRuntimeError(RuntimeError):
    pass


class LocalLlamaServer:
    def __init__(
        self,
        executable: Path,
        model: Path,
        port: int,
        process: subprocess.Popen[str] | None = None,
        context_size: int = 4096,
    ) -> None:
        if context_size < 512:
            raise LocalRuntimeError("local translation context size must be at least 512 tokens")
        self.executable, self.model, self.port, self.process = executable, model, port, process
        self.context_size = context_size
        self.log_path = Path(tempfile.gettempdir()) / f"whisper-subtitle-llama-{port}.log"
        self._log_stream: TextIO | None = None

    def start(self, timeout: float = 60.0) -> None:
        if self.process and self.process.poll() is None:
            return
        if not self.model.is_file() or not self.executable.is_file():
            raise LocalRuntimeError("llama-server executable or model is missing")
        for attempt in range(3):
            self._launch()
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if self.process is not None and self.process.poll() is not None:
                    details = self._read_log()
                    if attempt < 2 and self._is_port_conflict(details):
                        self._close_log()
                        self.port = self.available_port()
                        self.log_path = Path(tempfile.gettempdir()) / f"whisper-subtitle-llama-{self.port}.log"
                        break
                    message = f"llama-server exited with code {self.process.returncode}"
                    if details:
                        message += f"\n\n서버 로그:\n{details}"
                    raise LocalRuntimeError(message)
                try:
                    response = httpx.get(f"http://127.0.0.1:{self.port}/health", timeout=1.0)
                    if response.is_success:
                        return
                except httpx.HTTPError:
                    pass
                time.sleep(0.25)
            else:
                self.stop()
                raise LocalRuntimeError("llama-server did not become healthy before timeout")
        raise LocalRuntimeError("llama-server could not reserve a local port")

    def _launch(self) -> None:
        self._close_log()
        self.log_path.unlink(missing_ok=True)
        self._log_stream = self.log_path.open("w", encoding="utf-8")
        self.process = subprocess.Popen(
            [
                str(self.executable),
                "--model",
                str(self.model),
                "--host",
                "127.0.0.1",
                "--port",
                str(self.port),
                "--ctx-size",
                str(self.context_size),
                "--reasoning",
                "off",
            ],
            stdout=self._log_stream,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=hidden_window_creationflags(),
        )

    def _read_log(self) -> str:
        if self._log_stream is not None:
            self._log_stream.flush()
        try:
            lines = self.log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return ""
        return "\n".join(lines[-12:]).strip()

    @staticmethod
    def _is_port_conflict(details: str) -> bool:
        message = details.lower()
        return "address already in use" in message or "failed to bind" in message or "bind()" in message

    def _close_log(self) -> None:
        if self._log_stream is not None:
            self._log_stream.close()
            self._log_stream = None

    def stop(self) -> None:
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        self.process = None
        self._close_log()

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
