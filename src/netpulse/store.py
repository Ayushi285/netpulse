"""SQLite persistence for check results and incidents."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .checks import CheckResult

SCHEMA = """
CREATE TABLE IF NOT EXISTS results (
    id INTEGER PRIMARY KEY,
    ts TEXT NOT NULL,
    target TEXT NOT NULL,
    kind TEXT NOT NULL,
    ok INTEGER NOT NULL,
    latency_ms REAL,
    detail TEXT
);
CREATE INDEX IF NOT EXISTS idx_results_target_ts ON results(target, ts);

CREATE TABLE IF NOT EXISTS incidents (
    id INTEGER PRIMARY KEY,
    target TEXT NOT NULL,
    severity TEXT NOT NULL,
    opened_at TEXT NOT NULL,
    acked_at TEXT,
    acked_by TEXT,
    resolved_at TEXT,
    level INTEGER NOT NULL DEFAULT 1,
    detail TEXT
);
CREATE INDEX IF NOT EXISTS idx_incidents_open ON incidents(target, resolved_at);

CREATE TABLE IF NOT EXISTS incident_log (
    id INTEGER PRIMARY KEY,
    incident_id INTEGER NOT NULL REFERENCES incidents(id),
    ts TEXT NOT NULL,
    action TEXT NOT NULL,
    note TEXT
);
"""


def now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


class Store:
    def __init__(self, path: str | Path):
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    # results -------------------------------------------------------------
    def add_result(self, r: CheckResult, ts: datetime | None = None) -> None:
        self.db.execute(
            "INSERT INTO results(ts, target, kind, ok, latency_ms, detail) VALUES (?,?,?,?,?,?)",
            (iso(ts or now()), r.target, r.kind, int(r.ok), r.latency_ms, r.detail),
        )
        self.db.commit()

    def recent_results(self, target: str, limit: int) -> list[sqlite3.Row]:
        return self.db.execute(
            "SELECT * FROM results WHERE target=? ORDER BY id DESC LIMIT ?", (target, limit)
        ).fetchall()

    def uptime(self, target: str, since: datetime) -> float | None:
        row = self.db.execute(
            "SELECT COUNT(*) n, SUM(ok) up FROM results WHERE target=? AND ts>=?", (target, iso(since))
        ).fetchone()
        if not row["n"]:
            return None
        return round(100.0 * row["up"] / row["n"], 2)

    def latency_series(self, target: str, since: datetime) -> list[tuple[str, float | None]]:
        rows = self.db.execute(
            "SELECT ts, latency_ms FROM results WHERE target=? AND ts>=? ORDER BY ts", (target, iso(since))
        ).fetchall()
        return [(r["ts"], r["latency_ms"]) for r in rows]

    def prune(self, older_than_days: int = 30) -> None:
        self.db.execute("DELETE FROM results WHERE ts < ?", (iso(now() - timedelta(days=older_than_days)),))
        self.db.commit()

    # incidents -----------------------------------------------------------
    def open_incident(self, target: str) -> sqlite3.Row | None:
        return self.db.execute(
            "SELECT * FROM incidents WHERE target=? AND resolved_at IS NULL", (target,)
        ).fetchone()

    def create_incident(self, target: str, severity: str, detail: str, ts: datetime | None = None) -> int:
        ts = ts or now()
        cur = self.db.execute(
            "INSERT INTO incidents(target, severity, opened_at, detail) VALUES (?,?,?,?)",
            (target, severity, iso(ts), detail),
        )
        self.log(cur.lastrowid, "opened", detail, ts)
        return cur.lastrowid

    def resolve_incident(self, incident_id: int, detail: str, ts: datetime | None = None) -> None:
        ts = ts or now()
        self.db.execute("UPDATE incidents SET resolved_at=? WHERE id=?", (iso(ts), incident_id))
        self.log(incident_id, "resolved", detail, ts)

    def escalate_incident(self, incident_id: int, level: int, ts: datetime | None = None) -> None:
        ts = ts or now()
        self.db.execute("UPDATE incidents SET level=? WHERE id=?", (level, incident_id))
        self.log(incident_id, f"escalated to L{level}", None, ts)

    def ack_incident(self, incident_id: int, who: str, note: str = "") -> bool:
        cur = self.db.execute(
            "UPDATE incidents SET acked_at=?, acked_by=? WHERE id=? AND acked_at IS NULL AND resolved_at IS NULL",
            (iso(now()), who, incident_id),
        )
        if cur.rowcount:
            self.log(incident_id, f"acknowledged by {who}", note or None)
        self.db.commit()
        return bool(cur.rowcount)

    def log(self, incident_id: int, action: str, note: str | None, ts: datetime | None = None) -> None:
        self.db.execute(
            "INSERT INTO incident_log(incident_id, ts, action, note) VALUES (?,?,?,?)",
            (incident_id, iso(ts or now()), action, note),
        )
        self.db.commit()

    def incidents(self, since: datetime | None = None, open_only: bool = False) -> list[sqlite3.Row]:
        q = "SELECT * FROM incidents WHERE 1=1"
        args: list = []
        if open_only:
            q += " AND resolved_at IS NULL"
        if since:
            q += " AND (opened_at>=? OR resolved_at IS NULL OR resolved_at>=?)"
            args += [iso(since), iso(since)]
        q += " ORDER BY opened_at DESC"
        return self.db.execute(q, args).fetchall()

    def incident_log(self, incident_id: int) -> list[sqlite3.Row]:
        return self.db.execute(
            "SELECT * FROM incident_log WHERE incident_id=? ORDER BY id", (incident_id,)
        ).fetchall()
