"""Persistent owner-controlled one-shot gate for the A-NATURAL-01 campaign."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

CAMPAIGN_ID = "A-NATURAL-01"
CAMPAIGN_SCHEMA_VERSION = "project_a.natural_campaign_gate/1.0"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def ensure_schema(conn: sqlite3.Connection, applied_at: str) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS project_a_natural_campaign_gate (
            campaign_id TEXT PRIMARY KEY,
            status TEXT NOT NULL CHECK(status IN ('CLOSED','ARMED','CONSUMED')),
            slot_version INTEGER NOT NULL,
            consumed_ingest_id TEXT,
            consumed_event_id TEXT,
            consumed_at TEXT,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS project_a_natural_campaign_gate_meta (
            version TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL
        );
        """
    )
    conn.execute(
        "INSERT OR IGNORE INTO project_a_natural_campaign_gate "
        "(campaign_id,status,slot_version,updated_at) VALUES (?,?,?,?)",
        (CAMPAIGN_ID, "CLOSED", 0, applied_at),
    )
    conn.execute(
        "INSERT OR IGNORE INTO project_a_natural_campaign_gate_meta(version,applied_at) VALUES (?,?)",
        (CAMPAIGN_SCHEMA_VERSION, applied_at),
    )


def arm(conn: sqlite3.Connection) -> None:
    result = conn.execute(
        "UPDATE project_a_natural_campaign_gate SET status='ARMED', "
        "slot_version=slot_version+1, updated_at=? "
        "WHERE campaign_id=? AND status='CLOSED' AND consumed_ingest_id IS NULL",
        (_now(), CAMPAIGN_ID),
    )
    if result.rowcount != 1:
        raise RuntimeError("A-NATURAL-01 is not closed and empty")


def rollback(conn: sqlite3.Connection) -> None:
    result = conn.execute(
        "UPDATE project_a_natural_campaign_gate SET status='CLOSED', updated_at=? "
        "WHERE campaign_id=? AND status='ARMED' AND consumed_ingest_id IS NULL",
        (_now(), CAMPAIGN_ID),
    )
    if result.rowcount != 1:
        raise RuntimeError("A-NATURAL-01 is not an unused armed slot")


def consume(conn: sqlite3.Connection, *, ingest_id: str, event_id: str, consumed_at: str) -> bool:
    result = conn.execute(
        "UPDATE project_a_natural_campaign_gate SET status='CONSUMED', "
        "consumed_ingest_id=?, consumed_event_id=?, consumed_at=?, updated_at=? "
        "WHERE campaign_id=? AND status='ARMED' AND consumed_ingest_id IS NULL",
        (ingest_id, event_id, consumed_at, consumed_at, CAMPAIGN_ID),
    )
    return result.rowcount == 1


def snapshot(conn: sqlite3.Connection) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM project_a_natural_campaign_gate WHERE campaign_id=?", (CAMPAIGN_ID,)
    ).fetchone()
    if row is None:
        raise RuntimeError("A-NATURAL-01 gate is not initialized")
    return row
