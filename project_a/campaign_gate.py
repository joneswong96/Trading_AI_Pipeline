"""Persistent owner-controlled one-shot gates for approved natural campaigns."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

A_NATURAL_01 = "A-NATURAL-01"
A_NATURAL_02 = "A-NATURAL-02"
# Compatibility default for existing non-live callers. Live roots name theirs.
CAMPAIGN_ID = A_NATURAL_01
CAMPAIGN_IDS = (A_NATURAL_01, A_NATURAL_02)
CAMPAIGN_SCHEMA_VERSION = "project_a.natural_campaign_gate/1.1"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _require_campaign(campaign_id: str) -> str:
    if campaign_id not in CAMPAIGN_IDS:
        raise RuntimeError("campaign is not authorised")
    return campaign_id


def ensure_schema(conn: sqlite3.Connection, applied_at: str) -> None:
    # ``executescript`` implicitly commits SQLite transactions; these individual
    # statements preserve the owner-control transaction used by live arming.
    conn.execute(
        "CREATE TABLE IF NOT EXISTS project_a_natural_campaign_gate ("
        "campaign_id TEXT PRIMARY KEY,"
        "status TEXT NOT NULL CHECK(status IN ('CLOSED','ARMED','CONSUMED')),"
        "slot_version INTEGER NOT NULL,consumed_ingest_id TEXT,consumed_event_id TEXT,"
        "consumed_at TEXT,updated_at TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS project_a_natural_campaign_gate_meta ("
        "version TEXT PRIMARY KEY,applied_at TEXT NOT NULL)"
    )
    for campaign_id in CAMPAIGN_IDS:
        conn.execute(
            "INSERT OR IGNORE INTO project_a_natural_campaign_gate "
            "(campaign_id,status,slot_version,updated_at) VALUES (?,?,?,?)",
            (campaign_id, "CLOSED", 0, applied_at),
        )
    conn.execute(
        "INSERT OR IGNORE INTO project_a_natural_campaign_gate_meta(version,applied_at) VALUES (?,?)",
        (CAMPAIGN_SCHEMA_VERSION, applied_at),
    )


def arm(conn: sqlite3.Connection, *, campaign_id: str = CAMPAIGN_ID) -> None:
    campaign_id = _require_campaign(campaign_id)
    if conn.execute(
        "SELECT 1 FROM project_a_natural_campaign_gate "
        "WHERE status='ARMED' AND campaign_id<>?", (campaign_id,)
    ).fetchone() is not None:
        raise RuntimeError("another natural campaign already owns the acceptance slot")
    result = conn.execute(
        "UPDATE project_a_natural_campaign_gate SET status='ARMED', "
        "slot_version=slot_version+1, updated_at=? "
        "WHERE campaign_id=? AND status='CLOSED' AND consumed_ingest_id IS NULL",
        (_now(), campaign_id),
    )
    if result.rowcount != 1:
        raise RuntimeError(f"{campaign_id} is not closed and empty")


def rollback(conn: sqlite3.Connection, *, campaign_id: str = CAMPAIGN_ID) -> None:
    campaign_id = _require_campaign(campaign_id)
    result = conn.execute(
        "UPDATE project_a_natural_campaign_gate SET status='CLOSED', updated_at=? "
        "WHERE campaign_id=? AND status='ARMED' AND consumed_ingest_id IS NULL",
        (_now(), campaign_id),
    )
    if result.rowcount != 1:
        raise RuntimeError(f"{campaign_id} is not an unused armed slot")


def consume(
    conn: sqlite3.Connection, *, ingest_id: str, event_id: str, consumed_at: str,
    campaign_id: str = CAMPAIGN_ID,
) -> bool:
    campaign_id = _require_campaign(campaign_id)
    result = conn.execute(
        "UPDATE project_a_natural_campaign_gate SET status='CONSUMED', "
        "consumed_ingest_id=?, consumed_event_id=?, consumed_at=?, updated_at=? "
        "WHERE campaign_id=? AND status='ARMED' AND consumed_ingest_id IS NULL",
        (ingest_id, event_id, consumed_at, consumed_at, campaign_id),
    )
    return result.rowcount == 1


def snapshot(conn: sqlite3.Connection, *, campaign_id: str = CAMPAIGN_ID) -> sqlite3.Row:
    campaign_id = _require_campaign(campaign_id)
    row = conn.execute(
        "SELECT * FROM project_a_natural_campaign_gate WHERE campaign_id=?", (campaign_id,)
    ).fetchone()
    if row is None:
        raise RuntimeError(f"{campaign_id} gate is not initialized")
    return row
