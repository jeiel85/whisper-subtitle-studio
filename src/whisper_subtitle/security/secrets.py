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
        buffer = ctypes.create_string_buffer(raw)
        source = DATA_BLOB(len(raw), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)))
        target = DATA_BLOB()
        if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(target)):
            raise SecretStoreError("DPAPI encryption failed")
        try:
            return base64.b64encode(ctypes.string_at(target.pbData, target.cbData)).decode("ascii")
        finally:
            ctypes.windll.kernel32.LocalFree(target.pbData)

    @staticmethod
    def unprotect(value: str) -> str:
        """Return a value protected by :meth:`protect` for this Windows user."""
        if not hasattr(ctypes, "windll"):
            raise SecretStoreError("Windows DPAPI is required for secret storage")
        try:
            raw = base64.b64decode(value.encode("ascii"), validate=True)
        except (UnicodeEncodeError, ValueError) as exc:
            raise SecretStoreError("stored secret is not valid DPAPI data") from exc
        buffer = ctypes.create_string_buffer(raw)
        source = DATA_BLOB(len(raw), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)))
        target = DATA_BLOB()
        if not ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(source), None, None, None, None, 0, ctypes.byref(target)
        ):
            raise SecretStoreError("DPAPI decryption failed for the current Windows user")
        try:
            return ctypes.string_at(target.pbData, target.cbData).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise SecretStoreError("stored secret is not UTF-8 text") from exc
        finally:
            ctypes.windll.kernel32.LocalFree(target.pbData)
