from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterator
from pathlib import Path

from whisper_subtitle.jobs.state import JobState


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path)
        self.connection.row_factory = sqlite3.Row
        self.migrate()

    def migrate(self) -> None:
        self.connection.executescript("""
        CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS glossary (
          id INTEGER PRIMARY KEY AUTOINCREMENT, source_language TEXT NOT NULL,
          target_language TEXT NOT NULL, source_term TEXT NOT NULL, target_term TEXT NOT NULL,
          case_sensitive INTEGER NOT NULL DEFAULT 0, description TEXT, category TEXT,
          enabled INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS translation_memory (
          id INTEGER PRIMARY KEY AUTOINCREMENT, source_language TEXT NOT NULL,
          target_language TEXT NOT NULL, source_text TEXT NOT NULL, target_text TEXT NOT NULL,
          approved INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(source_language, target_language, source_text)
        );
        CREATE TABLE IF NOT EXISTS jobs (
          id TEXT PRIMARY KEY, source_path TEXT NOT NULL, state TEXT NOT NULL,
          checkpoint TEXT, error_code TEXT, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS job_events (
          id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL, event_type TEXT NOT NULL,
          old_state TEXT, new_state TEXT, payload TEXT,
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS projects (
          source_path TEXT PRIMARY KEY, project_path TEXT NOT NULL,
          fingerprint TEXT, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS recent_files (
          source_path TEXT PRIMARY KEY, opened_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS model_registry (
          model_id TEXT PRIMARY KEY, revision TEXT NOT NULL, installed_path TEXT,
          updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS runtime_registry (
          runtime_id TEXT PRIMARY KEY, version TEXT NOT NULL, installed_path TEXT,
          updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """)
        columns = {str(row[1]) for row in self.connection.execute("PRAGMA table_info(translation_memory)")}
        for name, definition in (
            ("normalized_source", "TEXT"),
            ("context_hash", "TEXT"),
            ("provider", "TEXT"),
            ("model", "TEXT"),
            ("quality_score", "REAL"),
            ("created_at", "TEXT"),
        ):
            if name not in columns:
                self.connection.execute(f"ALTER TABLE translation_memory ADD COLUMN {name} {definition}")
        self.connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_tm_lookup ON translation_memory(source_language,target_language,normalized_source)"
        )
        if self.connection.execute("SELECT COUNT(*) FROM schema_version").fetchone()[0] == 0:
            self.connection.execute("INSERT INTO schema_version VALUES (1)")
        version = self.connection.execute("SELECT version FROM schema_version").fetchone()[0]
        if version < 2:
            self.connection.execute(
                "UPDATE translation_memory SET model='qwen3-0.6b-q8' WHERE model IS NULL"
            )
            self.connection.execute("UPDATE schema_version SET version=2")
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()

    def lookup_translation(self, source_language: str, target_language: str, source_text: str, model: str | None = None) -> str | None:
        row = self.connection.execute(
            """SELECT target_text FROM translation_memory
               WHERE source_language=? AND target_language=? AND approved=1
               AND (model IS NULL OR model=?)
               AND (source_text=? OR normalized_source=?)
               ORDER BY (model IS NULL) DESC, source_text=? DESC LIMIT 1""",
            (source_language, target_language, model, source_text, _normalize_source(source_text), source_text),
        ).fetchone()
        return str(row[0]) if row else None

    def remember_translation(self, source_language: str, target_language: str, source_text: str, target_text: str, approved: bool = True, model: str | None = None) -> None:
        self.connection.execute(
            """INSERT INTO translation_memory(source_language,target_language,source_text,normalized_source,target_text,approved,created_at,model)
               VALUES(?,?,?,?,?,?,CURRENT_TIMESTAMP,?)
               ON CONFLICT(source_language,target_language,source_text)
               DO UPDATE SET normalized_source=excluded.normalized_source,target_text=excluded.target_text,
               approved=excluded.approved,model=excluded.model,updated_at=CURRENT_TIMESTAMP""",
            (source_language, target_language, source_text, _normalize_source(source_text), target_text, int(approved), model),
        )
        self.connection.commit()

    def active_glossary(self, source_language: str, target_language: str) -> Iterator[sqlite3.Row]:
        return iter(self.connection.execute(
            "SELECT source_term,target_term,case_sensitive FROM glossary WHERE source_language=? AND target_language=? AND enabled=1",
            (source_language, target_language),
        ))

    def add_glossary(self, source_language: str, target_language: str, source_term: str, target_term: str, case_sensitive: bool = False) -> None:
        self.connection.execute(
            "INSERT INTO glossary(source_language,target_language,source_term,target_term,case_sensitive) VALUES(?,?,?,?,?)",
            (source_language, target_language, source_term, target_term, int(case_sensitive)),
        )
        self.connection.commit()

    def glossary_rows(self, source_language: str, target_language: str) -> list[sqlite3.Row]:
        return list(self.connection.execute(
            "SELECT id,source_term,target_term,case_sensitive FROM glossary WHERE source_language=? AND target_language=? AND enabled=1 ORDER BY source_term",
            (source_language, target_language),
        ))

    def delete_glossary(self, entry_id: int) -> None:
        self.connection.execute("DELETE FROM glossary WHERE id=?", (entry_id,))
        self.connection.commit()

    def save_job(self, job_id: str, source_path: str, state: JobState, checkpoint: str | None = None, error_code: str | None = None) -> None:
        previous = self.connection.execute("SELECT state FROM jobs WHERE id=?", (job_id,)).fetchone()
        self.connection.execute(
            """INSERT INTO jobs(id,source_path,state,checkpoint,error_code) VALUES(?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET state=excluded.state,checkpoint=excluded.checkpoint,error_code=excluded.error_code,updated_at=CURRENT_TIMESTAMP""",
            (job_id, source_path, state.value, checkpoint, error_code),
        )
        old_state = str(previous[0]) if previous else None
        if old_state != state.value:
            self.connection.execute(
                "INSERT INTO job_events(job_id,event_type,old_state,new_state) VALUES(?,?,?,?)",
                (job_id, "state_changed", old_state, state.value),
            )
        self.connection.commit()

    def record_job_event(self, job_id: str, event_type: str, payload: str | None = None) -> None:
        self.connection.execute(
            "INSERT INTO job_events(job_id,event_type,payload) VALUES(?,?,?)",
            (job_id, event_type, payload),
        )
        self.connection.commit()

    def delete_job(self, job_id: str) -> None:
        self.connection.execute("DELETE FROM job_events WHERE job_id=?", (job_id,))
        self.connection.execute("DELETE FROM jobs WHERE id=?", (job_id,))
        self.connection.commit()

    def recoverable_jobs(self) -> Iterator[sqlite3.Row]:
        return iter(self.connection.execute("SELECT * FROM jobs WHERE state IN ('queued','running','paused','interrupted','failed') ORDER BY updated_at"))


def _normalize_source(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()
