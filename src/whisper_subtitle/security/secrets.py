from __future__ import annotations

import base64
import ctypes
from ctypes import wintypes


class SecretStoreError(RuntimeError):
    pass


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


class WindowsSecretStore:
    """DPAPI-backed secrets. Intentionally unavailable outside Windows."""

    @staticmethod
    def protect(value: str) -> str:
        if not hasattr(ctypes, "windll"):
            raise SecretStoreError("Windows DPAPI is required for secret storage")
        raw = value.encode("utf-8")
        source = DATA_BLOB(len(raw), ctypes.cast(ctypes.create_string_buffer(raw), ctypes.POINTER(ctypes.c_byte)))
        target = DATA_BLOB()
        if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(target)):
            raise SecretStoreError("DPAPI encryption failed")
        try:
            return base64.b64encode(ctypes.string_at(target.pbData, target.cbData)).decode("ascii")
        finally:
            ctypes.windll.kernel32.LocalFree(target.pbData)
