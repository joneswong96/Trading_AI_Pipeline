"""Additive Position V2 persistence, separate from legacy hypothetical 1R."""
from __future__ import annotations

import hashlib
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from contracts import canonical_json
from ingest.project_a.database import ProjectADatabase
from project_a.case_database import require_case_database
from project_a.market_profiles import MarketProfile, TargetExpiryPolicy

SCHEMA = r"""
CREATE TABLE IF NOT EXISTS project_a_position_v2_meta (version INTEGER PRIMARY KEY, checksum TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS project_a_position_v2_profiles (
 profile_id TEXT PRIMARY KEY, canonical_json TEXT NOT NULL, canonical_sha256 TEXT NOT NULL UNIQUE, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)), recorded_at TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS project_a_position_v2_profiles_no_update BEFORE UPDATE ON project_a_position_v2_profiles BEGIN SELECT RAISE(ABORT,'position profiles immutable'); END;
CREATE TRIGGER IF NOT EXISTS project_a_position_v2_profiles_no_delete BEFORE DELETE ON project_a_position_v2_profiles BEGIN SELECT RAISE(ABORT,'position profiles append-only'); END;
CREATE TABLE IF NOT EXISTS project_a_position_v2_candidates (
 candidate_id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE, profile_id TEXT NOT NULL REFERENCES project_a_position_v2_profiles(profile_id),
 origin TEXT NOT NULL CHECK(origin IN ('ANALYSIS','CODEX_SIMULATION')), direction TEXT NOT NULL CHECK(direction IN ('LONG','SHORT')), entry_price REAL NOT NULL, stop_price REAL NOT NULL,
 target_price REAL CHECK(target_price IS NULL), expiry_time TEXT CHECK(expiry_time IS NULL), status TEXT NOT NULL CHECK(status IN ('OPEN','CLOSED')), created_at TEXT NOT NULL, closed_at TEXT
);
CREATE TABLE IF NOT EXISTS project_a_position_v2_state_history (
 state_id INTEGER PRIMARY KEY AUTOINCREMENT, candidate_id TEXT NOT NULL REFERENCES project_a_position_v2_candidates(candidate_id), status TEXT NOT NULL CHECK(status IN ('OPEN','CLOSED')), recorded_at TEXT NOT NULL, detail_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS project_a_position_v2_close_evidence (
 close_evidence_id TEXT PRIMARY KEY, candidate_id TEXT NOT NULL REFERENCES project_a_position_v2_candidates(candidate_id), idempotency_key TEXT NOT NULL UNIQUE,
 close_reason TEXT NOT NULL CHECK(close_reason IN ('STOP','JONES','CODEX_SIMULATION','INVALIDATION')), actor TEXT NOT NULL, provenance TEXT NOT NULL, recorded_at TEXT NOT NULL, detail_json TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS project_a_position_v2_state_no_update BEFORE UPDATE ON project_a_position_v2_state_history BEGIN SELECT RAISE(ABORT,'position state history append-only'); END;
CREATE TRIGGER IF NOT EXISTS project_a_position_v2_state_no_delete BEFORE DELETE ON project_a_position_v2_state_history BEGIN SELECT RAISE(ABORT,'position state history append-only'); END;
CREATE TRIGGER IF NOT EXISTS project_a_position_v2_close_no_update BEFORE UPDATE ON project_a_position_v2_close_evidence BEGIN SELECT RAISE(ABORT,'position close evidence append-only'); END;
CREATE TRIGGER IF NOT EXISTS project_a_position_v2_close_no_delete BEFORE DELETE ON project_a_position_v2_close_evidence BEGIN SELECT RAISE(ABORT,'position close evidence append-only'); END;
"""
POSITION_SCHEMA_VERSION = 1
CHECKSUM = "sha256:" + hashlib.sha256(SCHEMA.encode()).hexdigest()


def _z(at: datetime) -> str:
    if at.tzinfo is None or at.utcoffset() is None: raise ValueError("timestamp must be timezone-aware")
    return at.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

def ensure_position_schema(conn: sqlite3.Connection) -> None:
    # sqlite3.executescript commits any surrounding transaction.  Refuse that
    # unsafe call pattern rather than silently breaking a caller's atomic unit.
    if conn.in_transaction:
        raise RuntimeError("Position V2 schema initialization requires no active transaction")
    conn.executescript(SCHEMA)
    conn.execute("INSERT OR IGNORE INTO project_a_position_v2_meta VALUES (?,?)", (POSITION_SCHEMA_VERSION, CHECKSUM))
    if [(r[0],r[1]) for r in conn.execute("SELECT version,checksum FROM project_a_position_v2_meta")] != [(POSITION_SCHEMA_VERSION,CHECKSUM)]:
        raise RuntimeError("Project A Position V2 schema mismatch")

class PositionStore:
    def __init__(self, path: str | Path | ProjectADatabase):
        self.database = path if isinstance(path, ProjectADatabase) else ProjectADatabase(require_case_database(path, surface="PositionStore"))
        self.database.migrate(_z(datetime.now(timezone.utc)))
        conn = self.database.connect()
        try:
            ensure_position_schema(conn)
        finally:
            conn.close()

    def register_profile(self, profile: MarketProfile, *, at: datetime) -> None:
        document = canonical_json(profile.canonical())
        with self.database.transaction(immediate=True) as conn:
            row = conn.execute(
                "SELECT canonical_json,canonical_sha256 FROM project_a_position_v2_profiles WHERE profile_id=?",
                (profile.profile_id,),
            ).fetchone()
            if row is not None:
                if row[0] != document or row[1] != profile.canonical_sha256:
                    raise RuntimeError("profile identity conflict")
                # The frozen profile ledger is certification evidence only. A
                # changed declared enabled flag is never a runtime activation.
                return
            conn.execute("INSERT INTO project_a_position_v2_profiles VALUES (?,?,?,?,?)", (profile.profile_id, document, profile.canonical_sha256, int(profile.enabled), _z(at)))

    def create_candidate(self, *, profile: MarketProfile, idempotency_key: str, direction: str, entry_price: float, stop_price: float, origin: str, at: datetime) -> str:
        if profile.target_expiry_policy is not TargetExpiryPolicy.NONE: raise ValueError("Position V2 accepts only NONE target/expiry profiles")
        if not idempotency_key or direction not in {"LONG","SHORT"} or origin not in {"ANALYSIS","CODEX_SIMULATION"} or entry_price <= 0 or stop_price <= 0: raise ValueError("invalid Position V2 candidate")
        if not profile.enabled:
            try:
                self.database.path.resolve(strict=False).relative_to(Path(tempfile.gettempdir()).resolve())
            except ValueError as exc:
                raise ValueError("disabled profile Position V2 requires OS temporary database") from exc
            if origin != "CODEX_SIMULATION":
                raise ValueError("disabled profile Position V2 requires CODEX_SIMULATION origin")
        self.register_profile(profile, at=at)
        candidate_id = "position_" + hashlib.sha256(idempotency_key.encode()).hexdigest()[:32]
        with self.database.transaction(immediate=True) as conn:
            row = conn.execute(
                "SELECT candidate_id,profile_id,origin,direction,entry_price,stop_price "
                "FROM project_a_position_v2_candidates WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            if row:
                expected = (profile.profile_id, origin, direction, float(entry_price), float(stop_price))
                if tuple(row[1:]) != expected:
                    raise RuntimeError("candidate idempotency conflict")
                return row[0]
            text = _z(at)
            conn.execute("INSERT INTO project_a_position_v2_candidates VALUES (?,?,?,?,?,?,?,NULL,NULL,'OPEN',?,NULL)", (candidate_id,idempotency_key,profile.profile_id,origin,direction,float(entry_price),float(stop_price),text))
            conn.execute("INSERT INTO project_a_position_v2_state_history(candidate_id,status,recorded_at,detail_json) VALUES (?,'OPEN',?,?)", (candidate_id,text,canonical_json({"origin":origin,"profile_sha256":profile.canonical_sha256})))
        return candidate_id

    def close(self, candidate_id: str, *, reason: str, actor: str, provenance: str, idempotency_key: str, at: datetime) -> None:
        if reason not in {"STOP","JONES","CODEX_SIMULATION","INVALIDATION"} or not provenance or not idempotency_key: raise ValueError("invalid Position V2 close")
        if (reason == "JONES") != (actor == "JONES") or (reason == "CODEX_SIMULATION") != (actor == "CODEX_SIMULATION"): raise ValueError("close actor is not authorised for reason")
        with self.database.transaction(immediate=True) as conn:
            existing = conn.execute(
                "SELECT candidate_id,close_reason,actor,provenance "
                "FROM project_a_position_v2_close_evidence WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            if existing:
                if tuple(existing) != (candidate_id, reason, actor, provenance):
                    raise RuntimeError("close idempotency conflict")
                return
            row = conn.execute("SELECT origin,status FROM project_a_position_v2_candidates WHERE candidate_id=?", (candidate_id,)).fetchone()
            if row is None: raise KeyError(candidate_id)
            if row[0] == "CODEX_SIMULATION" and actor == "JONES": raise ValueError("simulation cannot impersonate Jones")
            if row[1] != "OPEN": raise RuntimeError("candidate already closed")
            text = _z(at); evidence_id = "position_close_" + hashlib.sha256(idempotency_key.encode()).hexdigest()[:32]
            conn.execute("UPDATE project_a_position_v2_candidates SET status='CLOSED',closed_at=? WHERE candidate_id=?", (text,candidate_id))
            detail = canonical_json({"reason":reason,"actor":actor,"provenance":provenance})
            conn.execute("INSERT INTO project_a_position_v2_state_history(candidate_id,status,recorded_at,detail_json) VALUES (?,'CLOSED',?,?)", (candidate_id,text,detail))
            conn.execute("INSERT INTO project_a_position_v2_close_evidence VALUES (?,?,?,?,?,?,?,?)", (evidence_id,candidate_id,idempotency_key,reason,actor,provenance,text,detail))
