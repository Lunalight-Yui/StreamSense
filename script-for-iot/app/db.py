"""SQLite storage untuk readings, events, dan sessions."""
from __future__ import annotations

import json
import math
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Iterable

SCHEMA = """
CREATE TABLE IF NOT EXISTS readings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    device_id TEXT,
    lux REAL,
    noise_db REAL,
    temp_c REAL,
    humidity REAL,
    air_quality REAL,
    distance_cm REAL,
    presence INTEGER,
    on_air INTEGER,
    light_pwm REAL,
    fan INTEGER,
    buzzer INTEGER,
    ready_score REAL,
    health_score REAL,
    fatigue_risk REAL,
    alerts_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_readings_ts ON readings(ts);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    kind TEXT,
    severity TEXT,
    message TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts);

CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at REAL NOT NULL,
    ended_at REAL NOT NULL,
    duration_sec REAL,
    avg_temp REAL,
    avg_humidity REAL,
    avg_lux REAL,
    avg_noise REAL,
    peak_noise REAL,
    posture_alerts INTEGER,
    ready_score REAL,
    health_score REAL,
    summary_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_sessions_started ON sessions(started_at);
"""


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False, timeout=10)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def insert_reading(self, row: dict[str, Any]) -> int:
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO readings (
                    ts, device_id, lux, noise_db, temp_c, humidity, air_quality,
                    distance_cm, presence, on_air, light_pwm, fan, buzzer,
                    ready_score, health_score, fatigue_risk, alerts_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row["ts"],
                    row.get("device_id"),
                    row.get("lux"),
                    row.get("noise_db"),
                    row.get("temp_c"),
                    row.get("humidity"),
                    row.get("air_quality"),
                    row.get("distance_cm"),
                    int(bool(row.get("presence"))),
                    int(bool(row.get("on_air"))),
                    row.get("light_pwm"),
                    int(bool(row.get("fan"))),
                    int(bool(row.get("buzzer"))),
                    row.get("ready_score"),
                    row.get("health_score"),
                    row.get("fatigue_risk"),
                    json.dumps(row.get("alerts", []), separators=(",", ":")),
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def insert_event(self, ts: float, kind: str, severity: str, message: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO events (ts, kind, severity, message) VALUES (?, ?, ?, ?)",
                (ts, kind, severity, message),
            )
            self._conn.commit()

    def recent_events(self, limit: int = 30) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT ts, kind, severity, message FROM events ORDER BY id DESC LIMIT ?",
                (max(1, min(limit, 200)),),
            ).fetchall()
        return [dict(r) for r in rows]

    def history(self, minutes: int = 15, max_points: int = 240) -> list[dict[str, Any]]:
        since = time.time() - max(1, minutes) * 60
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT ts, lux, noise_db, temp_c, humidity, air_quality, distance_cm,
                       presence, on_air, ready_score, health_score, fatigue_risk
                FROM readings WHERE ts >= ? ORDER BY ts ASC
                """,
                (since,),
            ).fetchall()
        data = [dict(r) for r in rows]
        return _downsample(data, max_points)

    def session_history(self, limit: int = 10) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM sessions ORDER BY id DESC LIMIT ?",
                (max(1, min(limit, 100)),),
            ).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            if item.get("summary_json"):
                try:
                    item["summary"] = json.loads(item.pop("summary_json"))
                except json.JSONDecodeError:
                    item["summary"] = {}
            else:
                item.pop("summary_json", None)
            out.append(item)
        return out

    def insert_session(self, summary: dict[str, Any]) -> int:
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO sessions (
                    started_at, ended_at, duration_sec, avg_temp, avg_humidity,
                    avg_lux, avg_noise, peak_noise, posture_alerts, ready_score,
                    health_score, summary_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    summary["started_at"],
                    summary["ended_at"],
                    summary.get("duration_sec"),
                    summary.get("avg_temp"),
                    summary.get("avg_humidity"),
                    summary.get("avg_lux"),
                    summary.get("avg_noise"),
                    summary.get("peak_noise"),
                    summary.get("posture_alerts"),
                    summary.get("ready_score"),
                    summary.get("health_score"),
                    json.dumps(summary.get("details", {}), separators=(",", ":")),
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def range_rows(self, minutes: int = 15) -> list[dict[str, Any]]:
        since = time.time() - max(1, minutes) * 60
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT ts, device_id, lux, noise_db, temp_c, humidity, air_quality,
                       distance_cm, presence, on_air, ready_score, health_score,
                       fatigue_risk
                FROM readings WHERE ts >= ? ORDER BY ts ASC
                """,
                (since,),
            ).fetchall()
        return [dict(r) for r in rows]

    def prune(self, retention_days: int) -> int:
        cutoff = time.time() - max(1, retention_days) * 86400
        with self._lock:
            cur = self._conn.execute("DELETE FROM readings WHERE ts < ?", (cutoff,))
            cur2 = self._conn.execute("DELETE FROM events WHERE ts < ?", (cutoff,))
            self._conn.commit()
            return int(cur.rowcount or 0) + int(cur2.rowcount or 0)


def _downsample(rows: Iterable[dict[str, Any]], max_points: int) -> list[dict[str, Any]]:
    data = list(rows)
    if max_points <= 0 or len(data) <= max_points:
        return data
    step = math.ceil(len(data) / max_points)
    sampled = data[::step]
    if sampled and sampled[-1] is not data[-1]:
        sampled.append(data[-1])
    return sampled
