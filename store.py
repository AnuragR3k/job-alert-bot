"""Tiny SQLite store so the same job is never sent twice."""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timedelta


class Store:
    def __init__(self, path: str):
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS seen ("
            "job_key TEXT PRIMARY KEY, first_seen TEXT, source TEXT)"
        )
        self.conn.commit()
        self.prune()

    def is_seen(self, job_key: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM seen WHERE job_key = ?", (job_key,)
        ).fetchone()
        return row is not None

    def mark(self, job_key: str, source: str) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO seen (job_key, first_seen, source) VALUES (?, ?, ?)",
            (job_key, datetime.utcnow().isoformat(timespec="seconds"), source),
        )
        self.conn.commit()

    def prune(self, days: int = 30) -> None:
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat(timespec="seconds")
        self.conn.execute("DELETE FROM seen WHERE first_seen < ?", (cutoff,))
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()
