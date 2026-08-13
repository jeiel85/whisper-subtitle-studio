from __future__ import annotations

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
        """)
        if self.connection.execute("SELECT COUNT(*) FROM schema_version").fetchone()[0] == 0:
            self.connection.execute("INSERT INTO schema_version VALUES (1)")
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()

    def lookup_translation(self, source_language: str, target_language: str, source_text: str) -> str | None:
        row = self.connection.execute(
            "SELECT target_text FROM translation_memory WHERE source_language=? AND target_language=? AND source_text=? AND approved=1",
            (source_language, target_language, source_text),
        ).fetchone()
        return str(row[0]) if row else None

    def remember_translation(self, source_language: str, target_language: str, source_text: str, target_text: str, approved: bool = True) -> None:
        self.connection.execute(
            """INSERT INTO translation_memory(source_language,target_language,source_text,target_text,approved)
               VALUES(?,?,?,?,?) ON CONFLICT(source_language,target_language,source_text)
               DO UPDATE SET target_text=excluded.target_text, approved=excluded.approved, updated_at=CURRENT_TIMESTAMP""",
            (source_language, target_language, source_text, target_text, int(approved)),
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
        self.connection.execute(
            """INSERT INTO jobs(id,source_path,state,checkpoint,error_code) VALUES(?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET state=excluded.state,checkpoint=excluded.checkpoint,error_code=excluded.error_code,updated_at=CURRENT_TIMESTAMP""",
            (job_id, source_path, state.value, checkpoint, error_code),
        )
        self.connection.commit()

    def recoverable_jobs(self) -> Iterator[sqlite3.Row]:
        return iter(self.connection.execute("SELECT * FROM jobs WHERE state IN ('queued','running','paused','failed') ORDER BY updated_at"))
