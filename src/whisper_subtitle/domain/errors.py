from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class ErrorCode(StrEnum):
    MEDIA_NO_AUDIO = "MEDIA_NO_AUDIO"
    MEDIA_PROBE_FAILED = "MEDIA_PROBE_FAILED"
    MODEL_DOWNLOAD_FAILED = "MODEL_DOWNLOAD_FAILED"
    MODEL_CHECKSUM_FAILED = "MODEL_CHECKSUM_FAILED"
    FFMPEG_NOT_AVAILABLE = "FFMPEG_NOT_AVAILABLE"
    GPU_INIT_FAILED = "GPU_INIT_FAILED"
    WHISPER_FAILED = "WHISPER_FAILED"
    TRANSLATION_INVALID_JSON = "TRANSLATION_INVALID_JSON"
    TRANSLATION_TIMEOUT = "TRANSLATION_TIMEOUT"
    OUTPUT_PERMISSION_DENIED = "OUTPUT_PERMISSION_DENIED"
    DISK_SPACE_LOW = "DISK_SPACE_LOW"
    DATABASE_ERROR = "DATABASE_ERROR"


@dataclass
class AppError(Exception):
    code: ErrorCode
    user_message: str
    technical_message: str
    recoverable: bool = False

    def __str__(self) -> str:
        return self.user_message
