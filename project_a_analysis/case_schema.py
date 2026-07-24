"""Additive, transactional SQLite migration for the durable Project A Case core."""
from __future__ import annotations

import hashlib
import sqlite3


CASE_SCHEMA_VERSION = 1
CASE_SCHEMA = r"""
CREATE TABLE project_a_case_schema_meta (
  version INTEGER PRIMARY KEY,
  applied_at TEXT NOT NULL,
  checksum TEXT NOT NULL
);
CREATE TABLE project_a_cases (
  case_id TEXT PRIMARY KEY,
  identity_sha256 TEXT NOT NULL UNIQUE,
  generation INTEGER NOT NULL CHECK(generation >= 1),
  initial_canonical_event_id TEXT NOT NULL UNIQUE REFERENCES project_a_producer_events(canonical_event_id),
  level_id TEXT NOT NULL,
  level_version TEXT NOT NULL,
  symbol TEXT NOT NULL CHECK(symbol='XAUUSD'),
  feed TEXT NOT NULL CHECK(feed='ICMARKETS'),
  opened_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN (
    'BASELINE_PENDING','ACTIVE','CONTINUE_WATCHING','NO_CHANGE','THESIS_READY',
    'REJECTED','EXPIRED','INVALIDATED','TECHNICAL_FAILURE','WAITING_JONES',
    'ENTERED','SKIPPED','CLOSED'
  )),
  case_version INTEGER NOT NULL CHECK(case_version >= 1),
  created_at TEXT NOT NULL,
  UNIQUE(level_id,level_version,generation)
);
CREATE INDEX project_a_cases_active_idx
  ON project_a_cases(symbol,feed,status,expires_at,level_id,level_version,generation);
CREATE TRIGGER project_a_cases_identity_immutable BEFORE UPDATE OF
  case_id,identity_sha256,generation,initial_canonical_event_id,level_id,level_version,
  symbol,feed,opened_at,expires_at ON project_a_cases
BEGIN SELECT RAISE(ABORT, 'project_a_cases immutable identity facts'); END;
CREATE TRIGGER project_a_cases_no_delete BEFORE DELETE ON project_a_cases
BEGIN SELECT RAISE(ABORT, 'project_a_cases is append-only'); END;
CREATE TABLE project_a_case_story_map (
  case_id TEXT PRIMARY KEY REFERENCES project_a_cases(case_id),
  story_id TEXT NOT NULL UNIQUE REFERENCES project_a_analysis_stories(story_id),
  mapped_at TEXT NOT NULL
);
CREATE TRIGGER project_a_case_story_map_no_update BEFORE UPDATE ON project_a_case_story_map
BEGIN SELECT RAISE(ABORT, 'project_a_case_story_map is immutable'); END;
CREATE TRIGGER project_a_case_story_map_no_delete BEFORE DELETE ON project_a_case_story_map
BEGIN SELECT RAISE(ABORT, 'project_a_case_story_map is immutable'); END;
CREATE TABLE project_a_case_event_history (
  event_history_id INTEGER PRIMARY KEY AUTOINCREMENT,
  case_id TEXT NOT NULL REFERENCES project_a_cases(case_id),
  canonical_event_id TEXT NOT NULL UNIQUE REFERENCES project_a_producer_events(canonical_event_id),
  event_kind TEXT NOT NULL CHECK(event_kind IN ('INITIAL_LIQ','LIQ_RETOUCH')),
  touch_count INTEGER NOT NULL CHECK(touch_count >= 1),
  source_bar_time TEXT NOT NULL,
  liquidity_fingerprint_sha256 TEXT NOT NULL,
  facts_json TEXT NOT NULL,
  recorded_at TEXT NOT NULL,
  UNIQUE(case_id, touch_count, source_bar_time)
);
CREATE INDEX project_a_case_event_history_case_idx
  ON project_a_case_event_history(case_id,event_history_id);
CREATE TRIGGER project_a_case_event_history_no_update BEFORE UPDATE ON project_a_case_event_history
BEGIN SELECT RAISE(ABORT, 'project_a_case_event_history is append-only'); END;
CREATE TRIGGER project_a_case_event_history_no_delete BEFORE DELETE ON project_a_case_event_history
BEGIN SELECT RAISE(ABORT, 'project_a_case_event_history is append-only'); END;
CREATE TABLE project_a_case_baselines (
  case_id TEXT PRIMARY KEY REFERENCES project_a_cases(case_id),
  initial_canonical_event_id TEXT NOT NULL UNIQUE REFERENCES project_a_producer_events(canonical_event_id),
  liquidity_fingerprint_sha256 TEXT NOT NULL,
  liquidity_facts_json TEXT NOT NULL,
  baseline_analysis_id TEXT NOT NULL UNIQUE REFERENCES project_a_analysis_jobs(analysis_id),
  baseline_job_id TEXT NOT NULL UNIQUE REFERENCES project_a_analysis_jobs(job_id),
  bound_at TEXT NOT NULL
);
CREATE TRIGGER project_a_case_baselines_no_update BEFORE UPDATE ON project_a_case_baselines
BEGIN SELECT RAISE(ABORT, 'project_a_case_baselines is immutable'); END;
CREATE TRIGGER project_a_case_baselines_no_delete BEFORE DELETE ON project_a_case_baselines
BEGIN SELECT RAISE(ABORT, 'project_a_case_baselines is immutable'); END;
CREATE TABLE project_a_case_baseline_captures (
  case_id TEXT PRIMARY KEY REFERENCES project_a_cases(case_id),
  capture_manifest_sha256 TEXT NOT NULL,
  captured_at TEXT NOT NULL
);
CREATE TRIGGER project_a_case_baseline_captures_no_update BEFORE UPDATE ON project_a_case_baseline_captures
BEGIN SELECT RAISE(ABORT, 'project_a_case_baseline_captures is immutable'); END;
CREATE TRIGGER project_a_case_baseline_captures_no_delete BEFORE DELETE ON project_a_case_baseline_captures
BEGIN SELECT RAISE(ABORT, 'project_a_case_baseline_captures is immutable'); END;
CREATE TABLE project_a_case_state_history (
  state_history_id INTEGER PRIMARY KEY AUTOINCREMENT,
  case_id TEXT NOT NULL REFERENCES project_a_cases(case_id),
  case_version INTEGER NOT NULL,
  status TEXT NOT NULL,
  transition_code TEXT NOT NULL,
  recorded_at TEXT NOT NULL,
  detail_json TEXT NOT NULL
);
CREATE INDEX project_a_case_state_history_case_idx
  ON project_a_case_state_history(case_id,state_history_id);
CREATE TRIGGER project_a_case_state_history_no_update BEFORE UPDATE ON project_a_case_state_history
BEGIN SELECT RAISE(ABORT, 'project_a_case_state_history is append-only'); END;
CREATE TRIGGER project_a_case_state_history_no_delete BEFORE DELETE ON project_a_case_state_history
BEGIN SELECT RAISE(ABORT, 'project_a_case_state_history is append-only'); END;
CREATE TABLE project_a_case_audit (
  audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
  case_id TEXT REFERENCES project_a_cases(case_id),
  recorded_at TEXT NOT NULL,
  action TEXT NOT NULL,
  document_json TEXT NOT NULL
);
CREATE TRIGGER project_a_case_audit_no_update BEFORE UPDATE ON project_a_case_audit
BEGIN SELECT RAISE(ABORT, 'project_a_case_audit is append-only'); END;
CREATE TRIGGER project_a_case_audit_no_delete BEFORE DELETE ON project_a_case_audit
BEGIN SELECT RAISE(ABORT, 'project_a_case_audit is append-only'); END;
"""
CASE_SCHEMA_CHECKSUM = "sha256:" + hashlib.sha256(CASE_SCHEMA.encode("utf-8")).hexdigest()


def ensure_case_schema(conn: sqlite3.Connection, applied_at: str, *, sql: str | None = None) -> None:
    """Apply Case schema V1 atomically, or fail before changing unmanaged legacy data."""
    existing = {
        row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'project_a_case_%'"
        )
    }
    if existing and "project_a_case_schema_meta" not in existing:
        raise RuntimeError("unmanaged legacy Case tables require an explicit migration")
    if "project_a_case_schema_meta" in existing:
        rows = conn.execute(
            "SELECT version,checksum FROM project_a_case_schema_meta ORDER BY version"
        ).fetchall()
        if [(row[0], row[1]) for row in rows] != [(CASE_SCHEMA_VERSION, CASE_SCHEMA_CHECKSUM)]:
            raise RuntimeError("unsupported or partial Case schema")
        return
    body = CASE_SCHEMA if sql is None else sql
    safe_applied_at = applied_at.replace("'", "''")
    try:
        conn.executescript(
            "BEGIN IMMEDIATE;\n" + body +
            "\nINSERT INTO project_a_case_schema_meta(version,applied_at,checksum) VALUES "
            f"({CASE_SCHEMA_VERSION},'{safe_applied_at}','{CASE_SCHEMA_CHECKSUM}');\nCOMMIT;"
        )
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
