"""Additive, transactional SQLite migration for the durable Project A Case core."""
from __future__ import annotations

import hashlib
import sqlite3


CASE_SCHEMA_V1_VERSION = 1
CASE_SCHEMA_V1 = r"""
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
  ON project_a_cases(symbol,feed,status,level_id,level_version,generation);
CREATE TRIGGER project_a_cases_identity_immutable BEFORE UPDATE OF
  case_id,identity_sha256,generation,initial_canonical_event_id,level_id,level_version,
  symbol,feed,opened_at ON project_a_cases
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
CREATE TABLE project_a_renko_observations (
  observation_id TEXT PRIMARY KEY,
  canonical_event_id TEXT NOT NULL UNIQUE REFERENCES project_a_producer_events(canonical_event_id),
  event_name TEXT NOT NULL CHECK(event_name IN ('RENKO_E1','RENKO_E2','RENKO_MAIN','RENKO_FIRE','RENKO_RESET')),
  symbol TEXT NOT NULL CHECK(symbol='XAUUSD'),
  feed TEXT NOT NULL CHECK(feed='ICMARKETS'),
  timeframe TEXT NOT NULL CHECK(timeframe='5s'),
  source_bar_time TEXT NOT NULL,
  received_at TEXT NOT NULL,
  evidence_sha256 TEXT NOT NULL,
  event_json TEXT NOT NULL
);
CREATE INDEX project_a_renko_observations_time_idx
  ON project_a_renko_observations(symbol,feed,source_bar_time,received_at);
CREATE TRIGGER project_a_renko_observations_no_update BEFORE UPDATE ON project_a_renko_observations
BEGIN SELECT RAISE(ABORT, 'project_a_renko_observations is immutable'); END;
CREATE TRIGGER project_a_renko_observations_no_delete BEFORE DELETE ON project_a_renko_observations
BEGIN SELECT RAISE(ABORT, 'project_a_renko_observations is append-only'); END;
CREATE TABLE project_a_renko_observation_state_history (
  state_id INTEGER PRIMARY KEY AUTOINCREMENT,
  observation_id TEXT NOT NULL REFERENCES project_a_renko_observations(observation_id),
  status TEXT NOT NULL CHECK(status IN ('PENDING_REORDER','PROJECTED','ORPHAN_NO_PRIOR_LIQ','REJECTED')),
  recorded_at TEXT NOT NULL,
  detail_json TEXT NOT NULL
);
CREATE INDEX project_a_renko_observation_state_idx
  ON project_a_renko_observation_state_history(observation_id,state_id);
CREATE TRIGGER project_a_renko_observation_state_no_update BEFORE UPDATE ON project_a_renko_observation_state_history
BEGIN SELECT RAISE(ABORT, 'project_a_renko_observation_state_history is append-only'); END;
CREATE TRIGGER project_a_renko_observation_state_no_delete BEFORE DELETE ON project_a_renko_observation_state_history
BEGIN SELECT RAISE(ABORT, 'project_a_renko_observation_state_history is append-only'); END;
CREATE TABLE project_a_case_renko_projections (
  projection_id TEXT PRIMARY KEY,
  case_id TEXT NOT NULL REFERENCES project_a_cases(case_id),
  observation_id TEXT NOT NULL REFERENCES project_a_renko_observations(observation_id),
  event_name TEXT NOT NULL,
  case_version_before INTEGER NOT NULL,
  case_version_after INTEGER NOT NULL,
  e1_count INTEGER NOT NULL,
  disposition TEXT NOT NULL CHECK(disposition IN ('E1_REVIEW_QUEUED','CONTEXT_ONLY')),
  review_job_id TEXT REFERENCES project_a_analysis_jobs(job_id),
  projected_at TEXT NOT NULL,
  detail_json TEXT NOT NULL,
  UNIQUE(case_id, observation_id)
);
CREATE INDEX project_a_case_renko_projections_case_idx
  ON project_a_case_renko_projections(case_id,projection_id);
CREATE TRIGGER project_a_case_renko_projections_no_update BEFORE UPDATE ON project_a_case_renko_projections
BEGIN SELECT RAISE(ABORT, 'project_a_case_renko_projections is append-only'); END;
CREATE TRIGGER project_a_case_renko_projections_no_delete BEFORE DELETE ON project_a_case_renko_projections
BEGIN SELECT RAISE(ABORT, 'project_a_case_renko_projections is append-only'); END;
"""
CASE_SCHEMA_V1_CHECKSUM = "sha256:" + hashlib.sha256(CASE_SCHEMA_V1.encode("utf-8")).hexdigest()

# V2 is deliberately additive: V1 Case facts and their checksum remain
# independently verifiable, while supersession is an append-only relationship.
CASE_SCHEMA_VERSION = 2
CASE_SCHEMA_V2 = r"""
CREATE TABLE project_a_case_supersessions (
  prior_case_id TEXT PRIMARY KEY REFERENCES project_a_cases(case_id),
  successor_case_id TEXT NOT NULL UNIQUE REFERENCES project_a_cases(case_id),
  trigger_canonical_event_id TEXT NOT NULL UNIQUE REFERENCES project_a_producer_events(canonical_event_id),
  superseded_at TEXT NOT NULL,
  window_seconds INTEGER NOT NULL DEFAULT 600 CHECK(window_seconds=600)
);
CREATE INDEX project_a_case_supersessions_successor_idx
  ON project_a_case_supersessions(successor_case_id);
CREATE INDEX project_a_case_supersessions_trigger_idx
  ON project_a_case_supersessions(trigger_canonical_event_id);
CREATE TRIGGER project_a_case_supersessions_no_update BEFORE UPDATE ON project_a_case_supersessions
BEGIN SELECT RAISE(ABORT, 'project_a_case_supersessions is append-only'); END;
CREATE TRIGGER project_a_case_supersessions_no_delete BEFORE DELETE ON project_a_case_supersessions
BEGIN SELECT RAISE(ABORT, 'project_a_case_supersessions is append-only'); END;
"""
CASE_SCHEMA_V2_CHECKSUM = "sha256:" + hashlib.sha256(CASE_SCHEMA_V2.encode("utf-8")).hexdigest()
# Backward-compatible names refer to the current managed migration.
CASE_SCHEMA = CASE_SCHEMA_V2
CASE_SCHEMA_CHECKSUM = CASE_SCHEMA_V2_CHECKSUM
CASE_SCHEMA_HISTORY = (
    (CASE_SCHEMA_V1_VERSION, CASE_SCHEMA_V1_CHECKSUM),
    (CASE_SCHEMA_VERSION, CASE_SCHEMA_V2_CHECKSUM),
)
CASE_SCHEMA_V1_TABLES = frozenset((
    "project_a_case_schema_meta", "project_a_cases", "project_a_case_story_map",
    "project_a_case_event_history", "project_a_case_baselines", "project_a_case_baseline_captures",
    "project_a_case_state_history", "project_a_case_audit", "project_a_renko_observations",
    "project_a_renko_observation_state_history", "project_a_case_renko_projections",
))
CASE_SCHEMA_V2_TABLES = CASE_SCHEMA_V1_TABLES | frozenset(("project_a_case_supersessions",))
CASE_SCHEMA_V2_OBJECTS = frozenset((
    ("table", "project_a_case_supersessions"),
    ("index", "project_a_case_supersessions_successor_idx"),
    ("index", "project_a_case_supersessions_trigger_idx"),
    ("trigger", "project_a_case_supersessions_no_update"),
    ("trigger", "project_a_case_supersessions_no_delete"),
))


def _require_v2_objects(conn: sqlite3.Connection) -> None:
    actual = {
        (row[0], row[1]) for row in conn.execute(
            "SELECT type,name FROM sqlite_master "
            "WHERE name LIKE 'project_a_case_supersessions%'"
        )
    }
    missing = CASE_SCHEMA_V2_OBJECTS - actual
    if missing:
        names = ", ".join(f"{kind}:{name}" for kind, name in sorted(missing))
        raise RuntimeError(f"unsupported or partial Case schema: missing {names}")


def ensure_case_schema(conn: sqlite3.Connection, applied_at: str, *, sql: str | None = None) -> None:
    """Atomically initialize V2 or upgrade exactly-managed V1 databases."""
    existing = {
        row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND (name LIKE 'project_a_case_%' OR name LIKE 'project_a_renko_%')"
        )
    }
    if existing and "project_a_case_schema_meta" not in existing:
        raise RuntimeError("unmanaged legacy Case tables require an explicit migration")
    if "project_a_case_schema_meta" in existing:
        rows = conn.execute(
            "SELECT version,checksum FROM project_a_case_schema_meta ORDER BY version"
        ).fetchall()
        history = [(row[0], row[1]) for row in rows]
        if history == list(CASE_SCHEMA_HISTORY):
            if existing != CASE_SCHEMA_V2_TABLES:
                raise RuntimeError("unsupported or partial Case schema")
            _require_v2_objects(conn)
            return
        if history != [(CASE_SCHEMA_V1_VERSION, CASE_SCHEMA_V1_CHECKSUM)]:
            raise RuntimeError("unsupported or partial Case schema")
        if existing != CASE_SCHEMA_V1_TABLES:
            raise RuntimeError("unsupported or partial Case schema")
        body = CASE_SCHEMA_V2 if sql is None else sql
        try:
            conn.executescript(
                "BEGIN IMMEDIATE;\n" + body +
                "\nINSERT INTO project_a_case_schema_meta(version,applied_at,checksum) VALUES "
                f"({CASE_SCHEMA_VERSION},'{applied_at.replace(chr(39), chr(39) * 2)}','{CASE_SCHEMA_V2_CHECKSUM}');\nCOMMIT;"
            )
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        _require_v2_objects(conn)
        return
    body = (CASE_SCHEMA_V1 + "\n" + CASE_SCHEMA_V2) if sql is None else sql
    safe_applied_at = applied_at.replace("'", "''")
    try:
        conn.executescript(
            "BEGIN IMMEDIATE;\n" + body +
            "\nINSERT INTO project_a_case_schema_meta(version,applied_at,checksum) VALUES "
            f"({CASE_SCHEMA_V1_VERSION},'{safe_applied_at}','{CASE_SCHEMA_V1_CHECKSUM}');\n" +
            ("INSERT INTO project_a_case_schema_meta(version,applied_at,checksum) VALUES "
             f"({CASE_SCHEMA_VERSION},'{safe_applied_at}','{CASE_SCHEMA_V2_CHECKSUM}');\n" if sql is None else "") +
            "COMMIT;"
        )
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    if sql is None:
        _require_v2_objects(conn)
