"""运行快照与事件日志（SQLite）。"""

from __future__ import annotations

import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from dell_fan_controller.paths import get_app_root


@dataclass
class HistorySnapshot:
    timestamp: str
    cpu_max: float | None
    cpu2: float | None
    inlet: float | None
    exhaust: float | None
    fan_target: str | None
    fan_avg_rpm: float | None
    decision: str


@dataclass
class HistoryEvent:
    timestamp: str
    level: str
    message: str


class HistoryStore:
    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or (get_app_root() / "data" / "history.db")
        self._lock = threading.Lock()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS snapshots (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        ts TEXT NOT NULL,
                        cpu_max REAL,
                        cpu2 REAL,
                        inlet REAL,
                        exhaust REAL,
                        fan_target TEXT,
                        fan_avg_rpm REAL,
                        decision TEXT
                    );
                    CREATE INDEX IF NOT EXISTS idx_snapshots_ts ON snapshots(ts);

                    CREATE TABLE IF NOT EXISTS events (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        ts TEXT NOT NULL,
                        level TEXT NOT NULL,
                        message TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts);
                    """
                )
                conn.commit()
            finally:
                conn.close()

    def add_snapshot(
        self,
        *,
        cpu_max: float | None,
        cpu2: float | None,
        inlet: float | None,
        exhaust: float | None,
        fan_target: str | None,
        fan_avg_rpm: float | None,
        decision: str,
    ) -> None:
        ts = datetime.now().isoformat(timespec="seconds")
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO snapshots
                    (ts, cpu_max, cpu2, inlet, exhaust, fan_target, fan_avg_rpm, decision)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (ts, cpu_max, cpu2, inlet, exhaust, fan_target, fan_avg_rpm, decision),
                )
                conn.commit()
            finally:
                conn.close()

    def add_event(self, level: str, message: str) -> None:
        ts = datetime.now().isoformat(timespec="seconds")
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    "INSERT INTO events (ts, level, message) VALUES (?, ?, ?)",
                    (ts, level, message),
                )
                conn.commit()
            finally:
                conn.close()

    def get_snapshots(self, hours: int = 24, limit: int = 500) -> list[HistorySnapshot]:
        since = (datetime.now() - timedelta(hours=hours)).isoformat(timespec="seconds")
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    """
                    SELECT ts, cpu_max, cpu2, inlet, exhaust, fan_target, fan_avg_rpm, decision
                    FROM snapshots
                    WHERE ts >= ?
                    ORDER BY ts ASC
                    LIMIT ?
                    """,
                    (since, limit),
                ).fetchall()
            finally:
                conn.close()

        return [
            HistorySnapshot(
                timestamp=row["ts"],
                cpu_max=row["cpu_max"],
                cpu2=row["cpu2"],
                inlet=row["inlet"],
                exhaust=row["exhaust"],
                fan_target=row["fan_target"],
                fan_avg_rpm=row["fan_avg_rpm"],
                decision=row["decision"],
            )
            for row in rows
        ]

    def get_events(self, limit: int = 200) -> list[HistoryEvent]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    """
                    SELECT ts, level, message
                    FROM events
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            finally:
                conn.close()

        return [
            HistoryEvent(timestamp=row["ts"], level=row["level"], message=row["message"])
            for row in rows
        ]

    def prune(self, retention_days: int) -> None:
        cutoff = (datetime.now() - timedelta(days=retention_days)).isoformat(timespec="seconds")
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("DELETE FROM snapshots WHERE ts < ?", (cutoff,))
                conn.execute("DELETE FROM events WHERE ts < ?", (cutoff,))
                conn.commit()
            finally:
                conn.close()
