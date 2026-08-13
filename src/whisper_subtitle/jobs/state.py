from __future__ import annotations

from enum import StrEnum


class JobState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused"
    INTERRUPTED = "interrupted"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


VALID_TRANSITIONS = {
    JobState.QUEUED: {JobState.RUNNING, JobState.CANCELLED},
    JobState.RUNNING: {JobState.PAUSED, JobState.INTERRUPTED, JobState.COMPLETED, JobState.FAILED, JobState.CANCELLED},
    JobState.PAUSED: {JobState.RUNNING, JobState.CANCELLED},
    JobState.INTERRUPTED: {JobState.QUEUED, JobState.FAILED, JobState.CANCELLED},
    JobState.FAILED: {JobState.QUEUED},
}


def transition(current: JobState, target: JobState) -> JobState:
    if target not in VALID_TRANSITIONS.get(current, set()):
        raise ValueError(f"invalid job transition: {current} -> {target}")
    return target
