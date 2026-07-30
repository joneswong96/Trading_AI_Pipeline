"""Project A durable-output boundary.

This module deliberately knows nothing about Telegram, Notion, providers, or
credentials.  It atomically records safe, bounded payloads next to a validated
materialised result; a separately invoked dispatcher receives injected writers.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta, timezone
from typing import Any

from contracts import canonical_json

DESTINATIONS = ("TELEGRAM", "NOTION_CALL_LOG_V1")
MAX_TELEGRAM_CHARS = 1024
MAX_NOTION_CHARS = 1800
MAX_ATTEMPTS = 5
_SECRET_MARKERS = ("api_key", "authorization", "bearer ", "token=", "secret", "password")

_SCHEMA = r"""
CREATE TABLE IF NOT EXISTS project_a_durable_output_meta (
  version INTEGER PRIMARY KEY, checksum TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS project_a_durable_outputs (
  output_id TEXT PRIMARY KEY,
  dispatch_key TEXT NOT NULL UNIQUE,
  story_id TEXT NOT NULL REFERENCES project_a_analysis_stories(story_id),
  case_id TEXT NOT NULL REFERENCES project_a_cases(case_id),
  analysis_id TEXT REFERENCES project_a_analysis_results(analysis_id),
  output_kind TEXT NOT NULL CHECK(output_kind IN ('BASELINE','E1_UPDATE','JONES_DECISION')),
  payload_json TEXT NOT NULL,
  payload_sha256 TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS project_a_durable_outputs_story_idx ON project_a_durable_outputs(story_id,created_at);
CREATE TRIGGER IF NOT EXISTS project_a_durable_outputs_no_update BEFORE UPDATE ON project_a_durable_outputs
BEGIN SELECT RAISE(ABORT, 'project_a_durable_outputs is append-only'); END;
CREATE TRIGGER IF NOT EXISTS project_a_durable_outputs_no_delete BEFORE DELETE ON project_a_durable_outputs
BEGIN SELECT RAISE(ABORT, 'project_a_durable_outputs is append-only'); END;
CREATE TABLE IF NOT EXISTS project_a_durable_output_destinations (
  output_id TEXT NOT NULL REFERENCES project_a_durable_outputs(output_id),
  destination TEXT NOT NULL CHECK(destination IN ('TELEGRAM','NOTION_CALL_LOG_V1')),
  status TEXT NOT NULL CHECK(status IN ('PENDING','PROCESSING','DELIVERED','DEAD_LETTER')),
  attempt_count INTEGER NOT NULL DEFAULT 0,
  available_at TEXT NOT NULL,
  claimed_at TEXT,
  claimed_by TEXT,
  delivered_at TEXT,
  last_error_code TEXT,
  PRIMARY KEY(output_id,destination)
);
CREATE INDEX IF NOT EXISTS project_a_durable_output_claim_idx ON project_a_durable_output_destinations(status,available_at);
CREATE TABLE IF NOT EXISTS project_a_durable_output_attempts (
  attempt_id TEXT PRIMARY KEY, output_id TEXT NOT NULL, destination TEXT NOT NULL,
  attempted_at TEXT NOT NULL, worker_id TEXT, outcome TEXT NOT NULL CHECK(outcome IN ('RECOVERED','CLAIMED','DELIVERED','RETRY','DEAD_LETTER')),
  error_code TEXT, detail TEXT NOT NULL,
  FOREIGN KEY(output_id,destination) REFERENCES project_a_durable_output_destinations(output_id,destination)
);
CREATE TRIGGER IF NOT EXISTS project_a_durable_output_attempts_no_update BEFORE UPDATE ON project_a_durable_output_attempts
BEGIN SELECT RAISE(ABORT, 'project_a_durable_output_attempts is append-only'); END;
CREATE TRIGGER IF NOT EXISTS project_a_durable_output_attempts_no_delete BEFORE DELETE ON project_a_durable_output_attempts
BEGIN SELECT RAISE(ABORT, 'project_a_durable_output_attempts is append-only'); END;
"""
_CHECKSUM = "sha256:" + hashlib.sha256(_SCHEMA.encode()).hexdigest()


def utc_z(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(_SCHEMA)
    conn.execute("INSERT OR IGNORE INTO project_a_durable_output_meta(version,checksum) VALUES (1,?)", (_CHECKSUM,))
    rows = conn.execute("SELECT version,checksum FROM project_a_durable_output_meta ORDER BY version").fetchall()
    if [(row[0], row[1]) for row in rows] != [(1, _CHECKSUM)]:
        raise RuntimeError("Project A durable output schema mismatch")


def _digest(prefix: str, *parts: str) -> str:
    return prefix + hashlib.sha256("\n".join(parts).encode()).hexdigest()[:32]


def _safe_text(value: object, *, limit: int) -> str:
    if not isinstance(value, str):
        raise ValueError("output field must be text")
    text = "\n".join(" ".join(line.split()) for line in value.replace("\r", "").split("\n"))
    if not text or len(text) > limit or any(marker in text.lower() for marker in _SECRET_MARKERS):
        raise ValueError("unsafe or oversized output text")
    return text


def _estimate(grade: Mapping[str, Any]) -> str:
    direction = grade.get("expected_direction")
    confidence = grade.get("confidence")
    if direction not in {"LONG", "SHORT"} or isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
        raise ValueError("output requires direction and bounded confidence")
    return (
        "AI估算 / AI ESTIMATE (uncalibrated): "
        f"{direction} WIN% {round(confidence * 100):d}%"
    )


def format_result(*, case_id: str, grade: Mapping[str, Any]) -> tuple[str, str] | None:
    stage = grade.get("stage")
    if stage == "LIQ_BASELINE":
        kind, title = "BASELINE", "BASELINE WATCH"
    elif stage == "E1_DELTA":
        changes = grade.get("material_changes")
        # A valid E1 with only NO_MATERIAL_CHANGE is auditable in analysis, but is
        # intentionally not a normal output update.
        if not isinstance(changes, list) or not any(str(x) != "NO_MATERIAL_CHANGE" for x in changes):
            return None
        kind, title = "E1_UPDATE", "E1 UPDATE"
    else:
        raise ValueError("unsupported output stage")
    decision = grade.get("entry_decision")
    gate = grade.get("entry_gate")
    opportunity_grade = grade.get("grade")
    hypothesis = grade.get("setup_hypothesis")
    if (
        decision not in {"IN", "WAIT", "OUT"}
        or not isinstance(gate, str)
        or opportunity_grade not in {"A+", "A", "B+", "B", "C", "UNGRADABLE"}
        or hypothesis not in {"REJECTION", "BREAKOUT_CONTINUATION", "MIXED"}
    ):
        raise ValueError("output requires valid entry state")
    lines = [
        f"Project A | {title} | SHADOW",
        _estimate(grade),
        f"Opportunity {opportunity_grade} | Setup {hypothesis}",
        f"Entry {decision} | {gate}",
    ]
    if kind == "E1_UPDATE":
        lines.append(f"Material changes {len(grade['material_changes'])}")
    lines.extend((
        "Notify-only — no order",
        f"Case {case_id}",
        f"Result {grade['analysis_id']}",
    ))
    body = "\n".join(lines)
    return kind, _safe_text(body, limit=MAX_TELEGRAM_CHARS)


def format_jones_decision(*, case_id: str, decision: str, grade: Mapping[str, Any] | None) -> str:
    if decision not in {"ENTERED", "SKIPPED"}:
        raise ValueError("invalid Jones decision")
    lines = [
        "Project A | JONES DECISION | SHADOW",
        f"Case {case_id} | {decision}",
        "Notify-only — no order",
    ]
    if grade is not None:
        lines.append(_estimate(grade))
    return _safe_text("\n".join(lines), limit=MAX_TELEGRAM_CHARS)


def _notion_call_log(*, case_id: str, kind: str, grade: Mapping[str, Any] | None,
                     decision: str | None, at: str) -> dict[str, object]:
    """Exact Phase 1 Call Log V1 projection; never carries raw evidence."""
    direction = grade.get("expected_direction") if grade else None
    if direction not in {"LONG", "SHORT"}:
        direction = None
    title = _safe_text(f"Project A {kind} — {direction or decision or 'CASE'}", limit=120)
    reason = _safe_text(
        (
            (
                f"{_estimate(grade)} | Opportunity {grade['grade']} | "
                f"Setup {grade['setup_hypothesis']} | Entry {grade['entry_decision']}"
            )
            if grade else f"Jones decision: {decision}"
        )
        + f" | Case {case_id}",
        limit=500,
    )
    # These keys intentionally match the connected Call Log's existing schema.
    thesis = ({"ENTERED": "IN_TRADE", "SKIPPED": "CLOSED"}.get(decision)
              if decision is not None else {"IN": "ARMED", "WAIT": "WAIT", "OUT": "WAIT"}.get(grade.get("entry_decision") if grade else None, "WAIT"))
    return {"Call": title, "dir": direction.lower() if direction else None,
            "engine": "LIQ_V2", "event": kind, "raw": "",
            "reason": reason, "tf": "5m", "thesis_status": thesis,
            "time": at, "wake": False, "wake_id": case_id}


def enqueue_result(conn: sqlite3.Connection, *, case_id: str, story_id: str, analysis_id: str,
                   grade: Mapping[str, Any], at: str) -> str | None:
    rendered = format_result(case_id=case_id, grade=grade)
    if rendered is None:
        return None
    kind, text = rendered
    return _enqueue(conn, case_id=case_id, story_id=story_id, analysis_id=analysis_id,
                    kind=kind, text=text, notion=_notion_call_log(case_id=case_id, kind=kind, grade=grade, decision=None, at=at),
                    at=at, dispatch_key=f"result:{analysis_id}:{kind}")


def enqueue_jones_decision(conn: sqlite3.Connection, *, case_id: str, story_id: str, decision: str,
                           grade: Mapping[str, Any] | None, at: str) -> str:
    text = format_jones_decision(case_id=case_id, decision=decision, grade=grade)
    return _enqueue(conn, case_id=case_id, story_id=story_id, analysis_id=None,
                    kind="JONES_DECISION", text=text,
                    notion=_notion_call_log(case_id=case_id, kind="JONES_DECISION", grade=grade, decision=decision, at=at),
                    at=at, dispatch_key=f"jones:{story_id}:{decision}") or ""


def _enqueue(conn: sqlite3.Connection, *, case_id: str, story_id: str, analysis_id: str | None,
             kind: str, text: str, notion: Mapping[str, object], at: str, dispatch_key: str) -> str | None:
    output_id = _digest("output_", dispatch_key)
    payload = {"schema": "project_a.durable_output/1", "dispatch_key": dispatch_key,
               "TELEGRAM": text, "NOTION_CALL_LOG_V1": {k: v for k, v in notion.items() if v is not None}}
    payload_json = canonical_json(payload)
    if len(canonical_json(payload["NOTION_CALL_LOG_V1"])) > MAX_NOTION_CHARS:
        raise ValueError("oversized Notion Call Log payload")
    cursor = conn.execute(
        "INSERT OR IGNORE INTO project_a_durable_outputs(output_id,dispatch_key,story_id,case_id,analysis_id,output_kind,payload_json,payload_sha256,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
        (output_id, dispatch_key, story_id, case_id, analysis_id, kind, payload_json, hashlib.sha256(payload_json.encode()).hexdigest(), at),
    )
    if not cursor.rowcount:
        return None
    for destination in DESTINATIONS:
        conn.execute("INSERT INTO project_a_durable_output_destinations(output_id,destination,status,available_at) VALUES (?,?,'PENDING',?)", (output_id, destination, at))
    return output_id


class DurableOutputDispatcher:
    """Restart-safe, per-destination, at-least-once dispatcher.

    Enqueue is exactly idempotent locally. Remote delivery is necessarily
    at-least-once because Telegram and the legacy Notion writer provide no
    transactional acknowledgement shared with this SQLite database.
    """
    def __init__(self, database, writers: Mapping[str, Callable[[str | Mapping[str, object]], None]]):
        self.database = database
        self.writers = dict(writers)

    def dispatch_once(self, *, worker_id: str, at: datetime) -> bool:
        now = utc_z(at)
        with self.database.transaction(immediate=True) as conn:
            # A crashed owner never blocks recovery indefinitely. Recovery is
            # itself append-only audited and does not consume a delivery try.
            stale = conn.execute(
                "SELECT * FROM project_a_durable_output_destinations "
                "WHERE status='PROCESSING' AND claimed_at<=? "
                "ORDER BY output_id,destination",
                (utc_z(at - timedelta(minutes=5)),),
            ).fetchall()
            for abandoned in stale:
                conn.execute(
                    "UPDATE project_a_durable_output_destinations SET "
                    "status='PENDING',claimed_at=NULL,claimed_by=NULL "
                    "WHERE output_id=? AND destination=? AND status='PROCESSING'",
                    (abandoned["output_id"], abandoned["destination"]),
                )
                self._attempt(
                    conn, abandoned["output_id"], abandoned["destination"], now,
                    worker_id, "RECOVERED", None,
                    "stale processing lease recovered", abandoned["attempt_count"],
                )
            row = conn.execute(
                "SELECT d.*,o.payload_json,o.payload_sha256,o.dispatch_key "
                "FROM project_a_durable_output_destinations d "
                "JOIN project_a_durable_outputs o ON o.output_id=d.output_id "
                "WHERE d.status='PENDING' AND d.available_at<=? "
                "ORDER BY o.created_at,d.destination LIMIT 1",
                (now,),
            ).fetchone()
            if row is None:
                return False
            try:
                payload_document = json.loads(row["payload_json"])
                if (
                    hashlib.sha256(row["payload_json"].encode()).hexdigest()
                    != row["payload_sha256"]
                    or not isinstance(payload_document, dict)
                    or set(payload_document) != {
                        "schema", "dispatch_key", "TELEGRAM", "NOTION_CALL_LOG_V1",
                    }
                    or payload_document.get("schema") != "project_a.durable_output/1"
                    or payload_document.get("dispatch_key") != row["dispatch_key"]
                    or not isinstance(payload_document.get("TELEGRAM"), str)
                    or len(payload_document["TELEGRAM"]) > MAX_TELEGRAM_CHARS
                    or not isinstance(payload_document.get("NOTION_CALL_LOG_V1"), dict)
                    or len(canonical_json(payload_document["NOTION_CALL_LOG_V1"]))
                    > MAX_NOTION_CHARS
                ):
                    raise ValueError("payload identity or shape mismatch")
                payload = payload_document[row["destination"]]
            except (ValueError, TypeError, KeyError, json.JSONDecodeError):
                attempt_count = int(row["attempt_count"]) + 1
                conn.execute(
                    "UPDATE project_a_durable_output_destinations SET "
                    "status='DEAD_LETTER',attempt_count=?,last_error_code=? "
                    "WHERE output_id=? AND destination=?",
                    (
                        attempt_count, "PAYLOAD_INTEGRITY_FAILURE",
                        row["output_id"], row["destination"],
                    ),
                )
                self._attempt(
                    conn, row["output_id"], row["destination"], now, worker_id,
                    "DEAD_LETTER", "PAYLOAD_INTEGRITY_FAILURE",
                    "durable payload failed local integrity validation",
                    attempt_count,
                )
                return True
            conn.execute("UPDATE project_a_durable_output_destinations SET status='PROCESSING',claimed_at=?,claimed_by=?,attempt_count=attempt_count+1 WHERE output_id=? AND destination=?", (now, worker_id, row["output_id"], row["destination"]))
            attempt_count = conn.execute("SELECT attempt_count FROM project_a_durable_output_destinations WHERE output_id=? AND destination=?", (row["output_id"], row["destination"])).fetchone()[0]
            self._attempt(conn, row["output_id"], row["destination"], now, worker_id, "CLAIMED", None, "claimed", attempt_count)
        try:
            writer = self.writers.get(row["destination"])
            if writer is None:
                raise RuntimeError("DESTINATION_NOT_CONFIGURED")
            writer(payload)
        except Exception as exc:
            code = "DESTINATION_NOT_CONFIGURED" if str(exc) == "DESTINATION_NOT_CONFIGURED" else "DELIVERY_FAILED"
            with self.database.transaction(immediate=True) as conn:
                current = conn.execute("SELECT attempt_count FROM project_a_durable_output_destinations WHERE output_id=? AND destination=?", (row["output_id"], row["destination"])).fetchone()
                attempts = current[0]
                if attempts >= MAX_ATTEMPTS:
                    conn.execute("UPDATE project_a_durable_output_destinations SET status='DEAD_LETTER',last_error_code=? WHERE output_id=? AND destination=?", (code, row["output_id"], row["destination"]))
                    outcome, detail = "DEAD_LETTER", "bounded technical delivery failure"
                else:
                    retry = utc_z(at + timedelta(seconds=2 ** attempts))
                    conn.execute("UPDATE project_a_durable_output_destinations SET status='PENDING',available_at=?,claimed_at=NULL,claimed_by=NULL,last_error_code=? WHERE output_id=? AND destination=?", (retry, code, row["output_id"], row["destination"]))
                    outcome, detail = "RETRY", "bounded retry scheduled"
                self._attempt(conn, row["output_id"], row["destination"], now, worker_id, outcome, code, detail, attempts)
            return True
        with self.database.transaction(immediate=True) as conn:
            conn.execute("UPDATE project_a_durable_output_destinations SET status='DELIVERED',delivered_at=?,last_error_code=NULL WHERE output_id=? AND destination=?", (now, row["output_id"], row["destination"]))
            self._attempt(conn, row["output_id"], row["destination"], now, worker_id, "DELIVERED", None, "delivered", attempt_count)
        return True

    @staticmethod
    def _attempt(conn, output_id, destination, at, worker_id, outcome, code, detail, attempt_count) -> None:
        key = _digest("output_attempt_", output_id, destination, str(attempt_count), outcome)
        conn.execute(
            "INSERT OR IGNORE INTO project_a_durable_output_attempts"
            "(attempt_id,output_id,destination,attempted_at,worker_id,outcome,"
            "error_code,detail) VALUES (?,?,?,?,?,?,?,?)",
            (key, output_id, destination, at, worker_id, outcome, code, detail),
        )
