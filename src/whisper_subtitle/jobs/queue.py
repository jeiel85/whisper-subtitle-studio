from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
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
    checkpoint: dict[str, object] = field(default_factory=dict)
    cancel: Event = field(default_factory=Event, repr=False)
    pause: Event = field(default_factory=Event, repr=False)


class JobQueue:
    def __init__(self, database: Database | None = None) -> None:
        self._jobs: list[Job] = []
        self._lock = Lock()
        self._database = database

    def add(self, source: str) -> Job:
        normalized = str(Path(source).resolve())
        job = Job(source)
        with self._lock:
            if any(str(Path(item.source).resolve()) == normalized for item in self._jobs):
                raise ValueError(f"duplicate job: {source}")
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

    def update_checkpoint(self, job: Job, progress: float, **metadata: object) -> None:
        if not 0.0 <= progress <= 1.0:
            raise ValueError("job progress must be between 0 and 1")
        with self._lock:
            job.progress = progress
            job.checkpoint.update(metadata | {"progress": progress})
            self._persist(job)

    def request_cancel(self, job: Job) -> None:
        job.cancel.set()
        if job.state in {JobState.QUEUED, JobState.PAUSED, JobState.RUNNING}:
            self.set_state(job, JobState.CANCELLED)

    def cancel_all(self) -> None:
        for job in self.snapshot():
            self.request_cancel(job)

    def request_pause(self, job: Job) -> None:
        job.pause.set()
        if job.state == JobState.RUNNING:
            self.set_state(job, JobState.PAUSED)

    def resume(self, job: Job) -> None:
        job.pause.clear()
        if job.state == JobState.PAUSED:
            self.set_state(job, JobState.RUNNING)

    def move(self, job: Job, offset: int) -> None:
        with self._lock:
            index = self._jobs.index(job)
            target = max(0, min(len(self._jobs) - 1, index + offset))
            if target != index:
                self._jobs.insert(target, self._jobs.pop(index))
                if self._database:
                    self._database.record_job_event(job.id, "reordered", str(target))

    def remove(self, job: Job) -> None:
        if job.state not in {JobState.COMPLETED, JobState.CANCELLED, JobState.FAILED}:
            raise ValueError("only terminal jobs can be removed")
        with self._lock:
            self._jobs.remove(job)
            if self._database:
                self._database.delete_job(job.id)

    def recover(self) -> list[Job]:
        if not self._database:
            return []
        recovered: list[Job] = []
        for row in self._database.recoverable_jobs():
            interrupted = row["state"] == JobState.RUNNING.value
            state = JobState.INTERRUPTED if interrupted else JobState(row["state"])
            try:
                checkpoint = json.loads(row["checkpoint"] or "{}")
            except json.JSONDecodeError:
                checkpoint = {}
            progress = float(checkpoint.get("progress", 0.0))
            job = Job(str(row["source_path"]), str(row["id"]), state, progress, row["error_code"], checkpoint)
            if interrupted:
                self._database.record_job_event(job.id, "interrupted_recovered")
                self._persist(job)
                self.set_state(job, JobState.QUEUED)
            recovered.append(job)
        with self._lock:
            self._jobs.extend(recovered)
        return recovered

    def _persist(self, job: Job) -> None:
        if self._database:
            self._database.save_job(
                job.id, job.source, job.state,
                checkpoint=json.dumps(job.checkpoint, ensure_ascii=False, sort_keys=True), error_code=job.error,
            )
