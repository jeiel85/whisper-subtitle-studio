from pathlib import Path

import pytest

from whisper_subtitle.jobs.queue import JobQueue
from whisper_subtitle.jobs.state import JobState
from whisper_subtitle.media.fingerprint import fingerprint
from whisper_subtitle.persistence.database import Database
from whisper_subtitle.subtitle.naming import resolve_collision, subtitle_path


def test_job_lifecycle() -> None:
    queue = JobQueue()
    job = queue.add("movie.mp4")
    queue.set_state(job, JobState.RUNNING)
    queue.request_pause(job)
    queue.resume(job)
    queue.request_cancel(job)
    assert job.state == JobState.CANCELLED


def test_collision_policy(tmp_path: Path) -> None:
    target = subtitle_path(tmp_path / "movie.mp4", "ko", "srt")
    target.write_text("x")
    assert resolve_collision(target, "skip") is None
    assert resolve_collision(target, "rename") == tmp_path / "movie.kr.1.srt"
    with pytest.raises(FileExistsError):
        resolve_collision(target, "ask")


def test_job_recovery_turns_interrupted_job_into_queue(tmp_path: Path) -> None:
    database = Database(tmp_path / "jobs.sqlite3")
    database.save_job("job-1", "movie.mp4", JobState.RUNNING)
    recovered = JobQueue(database).recover()
    assert recovered[0].state == JobState.QUEUED
    events = database.connection.execute(
        "SELECT new_state FROM job_events WHERE job_id='job-1' ORDER BY id"
    ).fetchall()
    assert [event["new_state"] for event in events if event["new_state"]] == ["running", "interrupted", "queued"]


def test_job_checkpoint_survives_recovery(tmp_path: Path) -> None:
    database = Database(tmp_path / "jobs.sqlite3")
    queue = JobQueue(database)
    job = queue.add("movie.mp4")
    queue.update_checkpoint(job, 0.42, stage="transcription", segment=12)
    recovered = JobQueue(database).recover()
    assert recovered[0].progress == 0.42
    assert recovered[0].checkpoint["stage"] == "transcription"


def test_failed_job_can_retry(tmp_path: Path) -> None:
    queue = JobQueue(Database(tmp_path / "jobs.sqlite3"))
    job = queue.add("movie.mp4")
    queue.set_state(job, JobState.RUNNING)
    queue.set_state(job, JobState.FAILED)
    queue.set_state(job, JobState.QUEUED)
    assert job.state == JobState.QUEUED


def test_queue_rejects_duplicate_sources_and_records_state_events(tmp_path: Path) -> None:
    database = Database(tmp_path / "jobs.sqlite3")
    queue = JobQueue(database)
    job = queue.add(str(tmp_path / "movie.mp4"))
    with pytest.raises(ValueError, match="duplicate job"):
        queue.add(str(tmp_path / "." / "movie.mp4"))
    queue.set_state(job, JobState.RUNNING)
    events = database.connection.execute(
        "SELECT old_state, new_state FROM job_events WHERE job_id=? ORDER BY id", (job.id,)
    ).fetchall()
    assert [(event["old_state"], event["new_state"]) for event in events] == [
        (None, "queued"),
        ("queued", "running"),
    ]


def test_terminal_job_removal_removes_persisted_record(tmp_path: Path) -> None:
    database = Database(tmp_path / "jobs.sqlite3")
    queue = JobQueue(database)
    job = queue.add("movie.mp4")
    queue.request_cancel(job)
    queue.remove(job)
    assert list(database.recoverable_jobs()) == []


def test_fingerprint_changes_with_content(tmp_path: Path) -> None:
    media = tmp_path / "clip.wav"
    media.write_bytes(b"a")
    first = fingerprint(media)
    media.write_bytes(b"b")
    assert fingerprint(media) != first
