"""SQLite catalog storing video processing jobs, validated clips, and audit history."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from clipforge.schemas import ValidationReport

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS video_jobs (
    job_id TEXT PRIMARY KEY,
    source_ref TEXT NOT NULL,
    model_used TEXT NOT NULL,
    duration_sec REAL NOT NULL,
    accepted_count INTEGER NOT NULL,
    rejected_count INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS clips (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL,
    clip_id TEXT NOT NULL,
    start_sec REAL NOT NULL,
    end_sec REAL NOT NULL,
    duration_sec REAL NOT NULL,
    category TEXT NOT NULL,
    headline TEXT NOT NULL,
    title TEXT NOT NULL,
    adjustments_json TEXT NOT NULL,
    output_path TEXT,
    FOREIGN KEY (job_id) REFERENCES video_jobs(job_id)
);
"""


class ClipForgeStorage:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)

    def save_job(
        self,
        *,
        job_id: str,
        source_ref: str,
        model_used: str,
        duration_sec: float,
        report: ValidationReport,
        output_paths: dict[str, str] | None = None,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        paths = output_paths or {}
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO video_jobs
                (job_id, source_ref, model_used, duration_sec, accepted_count, rejected_count, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (job_id, source_ref, model_used, duration_sec, len(report.accepted), len(report.rejected), now),
            )
            for clip in report.accepted:
                conn.execute(
                    """
                    INSERT INTO clips
                    (job_id, clip_id, start_sec, end_sec, duration_sec, category, headline, title, adjustments_json, output_path)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        job_id,
                        clip.clip_id,
                        clip.start_sec,
                        clip.end_sec,
                        clip.duration_sec,
                        clip.category,
                        clip.headline,
                        clip.title,
                        json.dumps(clip.adjustments, ensure_ascii=False),
                        paths.get(clip.clip_id),
                    ),
                )

    def list_jobs(self, limit: int = 10) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM video_jobs ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]
