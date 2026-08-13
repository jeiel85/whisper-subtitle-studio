from __future__ import annotations

from dataclasses import dataclass, field
from threading import Event, Lock
from uuid import uuid4

from whisper_subtitle.jobs.state import JobState, transition
from whisper_subtitle.persistence.database import Database


@dataclass
class Job:
    source: str
    id: str = field(default_factory=lambda: str(uuid4()))
    state: JobState = JobState.QUEUED
    progress: float = 0.0
    error: str | None = None
    cancel: Event = field(default_factory=Event, repr=False)
    pause: Event = field(default_factory=Event, repr=False)


class JobQueue:
    def __init__(self, database: Database | None = None) -> None:
        self._jobs: list[Job] = []
        self._lock = Lock()
        self._database = database

    def add(self, source: str) -> Job:
        job = Job(source)
        with self._lock:
            self._jobs.append(job)
            self._persist(job)
        return job

    def snapshot(self) -> list[Job]:
        with self._lock:
            return list(self._jobs)

    def set_state(self, job: Job, target: JobState) -> None:
        with self._lock:
            job.state = transition(job.state, target)
            self._persist(job)

    def request_cancel(self, job: Job) -> None:
        job.cancel.set()
        if job.state in {JobState.QUEUED, JobState.PAUSED, JobState.RUNNING}:
            self.set_state(job, JobState.CANCELLED)

    def request_pause(self, job: Job) -> None:
        job.pause.set()
        if job.state == JobState.RUNNING:
            self.set_state(job, JobState.PAUSED)

    def resume(self, job: Job) -> None:
        job.pause.clear()
        if job.state == JobState.PAUSED:
            self.set_state(job, JobState.RUNNING)

    def recover(self) -> list[Job]:
        if not self._database:
            return []
        recovered: list[Job] = []
        for row in self._database.recoverable_jobs():
            state = JobState.QUEUED if row["state"] == JobState.RUNNING.value else JobState(row["state"])
            job = Job(str(row["source_path"]), str(row["id"]), state, error=row["error_code"])
            recovered.append(job)
        with self._lock:
            self._jobs.extend(recovered)
        return recovered

    def _persist(self, job: Job) -> None:
        if self._database:
            self._database.save_job(job.id, job.source, job.state, error_code=job.error)
