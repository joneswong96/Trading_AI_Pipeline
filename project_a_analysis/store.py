"""Transactional story memory, durable jobs, results, and audit operations."""
from __future__ import annotations

import hashlib
import json
import math
import os
import sqlite3
from dataclasses import dataclass
from decimal import Decimal
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping

from contracts import PROJECT_A_GRADE_SCHEMA_V2, canonical_json, validate_contract
from ingest.project_a.database import ProjectADatabase
from project_a.case_database import require_case_database
from project_a.case_contract import CASE_TERMINAL_STATES, RENKO_MATERIAL_EVENTS, case_creation_rejection
from project_a.v1_policy import CASE_GROUPING_WINDOW
from project_a.product_contract import (
    TRAJECTORY_FIELDS, trajectory_template, validate_analysis_result, with_result_availability,
)
from project_a.failure_detail import safe_failure_json
from project_a.durable_outputs import (
    ensure_schema as ensure_durable_output_schema,
    enqueue_jones_decision, enqueue_result,
)

from .capability import degraded_evidence_gate, evidence_capabilities
from .case_schema import ensure_case_schema
from .outcomes import OutcomeStore, create_candidate, ensure_outcome_schema
from .position_store import PositionStore, ensure_position_schema
from .schema import ensure_routing_ledger_schema, ensure_runtime_attestation_schema, ensure_schema
from .story_memory import build_story_memory


ONE_SHOT_CAPTURE_RECOVERY_JOB_ID = "job_d9747730e242d92b64240a6fc23857ab"
OWNER_CAPTURE_RECOVERY_CONFIRMATION = "OWNER-AUTHORIZED-ONE-SHOT-RECOVERY"
OWNER_REPEAT_CAPTURE_RECOVERY_CONFIRMATION = "OWNER-AUTHORIZED-REPEAT-CAPTURE-RECOVERY"
OWNER_FINAL_CAPTURE_DIAGNOSTIC_CONFIRMATION = "OWNER-AUTHORIZED-FINAL-CAPTURE-DIAGNOSTIC"


def utc_z(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _digest(prefix: str, *parts: str) -> str:
    return prefix + hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()[:32]


def _sha(document: Any) -> str:
    return hashlib.sha256(canonical_json(document).encode("utf-8")).hexdigest()


def _audit(conn: sqlite3.Connection, *, at: str, action: str, document: dict,
           story_id: str | None = None, job_id: str | None = None) -> str:
    row = conn.execute(
        "SELECT record_hash FROM project_a_analysis_audit ORDER BY audit_id DESC LIMIT 1"
    ).fetchone()
    previous = row["record_hash"] if row else "0" * 64
    envelope = {
        "recorded_at": at,
        "story_id": story_id,
        "job_id": job_id,
        "action": action,
        "document": document,
        "previous_hash": previous,
    }
    record_hash = _sha(envelope)
    conn.execute(
        "INSERT INTO project_a_analysis_audit(recorded_at,story_id,job_id,action,"
        "document_json,previous_hash,record_hash) VALUES (?,?,?,?,?,?,?)",
        (at, story_id, job_id, action, canonical_json(document), previous, record_hash),
    )
    return record_hash


def _active_story(conn: sqlite3.Connection, *, before_source_time: str | None = None) -> sqlite3.Row | None:
    if conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='project_a_producer_events'"
    ).fetchone() is None:
        return None
    parameters: tuple[str, ...] = ()
    time_clause = ""
    if before_source_time is not None:
        time_clause = "AND e.source_bar_time < ? "
        parameters = (before_source_time,)
    row = conn.execute(
        "SELECT s.* FROM project_a_analysis_stories s "
        "JOIN project_a_producer_events e ON e.canonical_event_id=s.liquidity_event_id "
        "WHERE 1=1 " + time_clause +
        "ORDER BY e.source_bar_time DESC,s.created_at DESC,s.story_id DESC LIMIT 1",
        parameters,
    ).fetchone()
    if row is None:
        return None
    closed = conn.execute(
        "SELECT 1 FROM project_a_story_state_history WHERE story_id=? AND status='CLOSED' LIMIT 1",
        (row["story_id"],),
    ).fetchone()
    return None if closed else row


def _latest_result(conn: sqlite3.Connection, story_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT r.* FROM project_a_analysis_results r "
        "JOIN project_a_analysis_jobs j ON j.analysis_id=r.analysis_id "
        "WHERE r.story_id=? ORDER BY j.e1_count DESC,r.completed_at DESC LIMIT 1",
        (story_id,),
    ).fetchone()


def _story_memory(conn: sqlite3.Connection, story_id: str) -> tuple[dict, dict]:
    """Build the scalable, deterministic Story Memory for one Case chain.

    Returns ``(memory, health)``. Never raises on chain length: history is
    represented via a complete manifest plus reproducible per-Case segments, and
    only an over-hard-limit compact form fails closed (recorded, Case preserved).
    """
    story = conn.execute(
        "SELECT * FROM project_a_analysis_stories WHERE story_id=?", (story_id,)
    ).fetchone()
    state = conn.execute(
        "SELECT * FROM project_a_story_state_history WHERE story_id=? "
        "ORDER BY state_id DESC LIMIT 1", (story_id,),
    ).fetchone()
    rows = conn.execute(
        "SELECT r.analysis_id,r.parent_analysis_id,r.completed_at,r.grade_json,r.grade_sha256,"
        "j.stage,j.e1_count FROM project_a_analysis_results r JOIN project_a_analysis_jobs j "
        "ON j.analysis_id=r.analysis_id WHERE r.story_id=? "
        "ORDER BY j.e1_count ASC,r.completed_at ASC", (story_id,),
    ).fetchall()
    analyses = [
        {
            "analysis_id": row["analysis_id"],
            "parent_analysis_id": row["parent_analysis_id"],
            "stage": row["stage"],
            "e1_count": row["e1_count"],
            "completed_at": row["completed_at"],
            "grade_sha256": row["grade_sha256"],
            "grade": json.loads(row["grade_json"]),
        }
        for row in rows
    ]
    latest_state = (
        {
            "status": state["status"],
            "e1_count": state["e1_count"],
            "big_picture": json.loads(state["big_picture_json"]),
            "liquidity_baseline_analysis_id": state["liquidity_baseline_analysis_id"],
            "latest_analysis_id": state["latest_analysis_id"],
            "latest_grade": json.loads(state["latest_grade_json"]) if state["latest_grade_json"] else None,
        } if state else None
    )
    return build_story_memory(story=dict(story) if story else None,
                              latest_state=latest_state, analyses=analyses)


def _record_story_memory_health(conn: sqlite3.Connection, story_id: str, health: Mapping[str, Any],
                                *, at: str) -> None:
    conn.execute(
        "INSERT INTO project_a_story_memory_health(story_id,recorded_at,status,analysis_count,"
        "canonical_bytes,detail) VALUES (?,?,?,?,?,?) ON CONFLICT(story_id) DO UPDATE SET "
        "recorded_at=excluded.recorded_at,status=excluded.status,analysis_count=excluded.analysis_count,"
        "canonical_bytes=excluded.canonical_bytes,detail=excluded.detail",
        (story_id, at, health["status"], health["analysis_count"], health["canonical_bytes"],
         health.get("detail")),
    )


def _bounded_story_context(conn: sqlite3.Connection, story_id: str) -> dict:
    memory, _ = _story_memory(conn, story_id)
    return memory


def _e1_delta_evidence_request(conn: sqlite3.Connection, story_id: str) -> dict[str, Any]:
    from project_a_capture_service.plans import E1_READ_IDS, E1_SCREENSHOT_IDS

    row = conn.execute(
        "SELECT request_context_json FROM project_a_analysis_jobs WHERE story_id=? "
        "AND stage='LIQ_BASELINE' ORDER BY requested_at LIMIT 1", (story_id,),
    ).fetchone()
    if row is None:
        raise RuntimeError("E1 requires a durable LIQ baseline capture request")
    baseline = json.loads(row["request_context_json"])["capture"]["accepted_request"]
    reads = [
        item for item in baseline.get("structured_reads", [])
        if item.get("request_id") in E1_READ_IDS
    ]
    screenshots = [
        item for item in baseline.get("screenshot_requests", [])
        if item.get("request_id") in E1_SCREENSHOT_IDS
    ]
    if {item.get("request_id") for item in reads} != E1_READ_IDS:
        raise RuntimeError("baseline request cannot provide the bounded E1 read set")
    if {item.get("request_id") for item in screenshots} != E1_SCREENSHOT_IDS:
        raise RuntimeError("baseline request cannot provide the bounded E1 screenshot set")
    return {
        "schema_version": "project_a.e1_delta_capture/1.0",
        "structured_reads": reads,
        "screenshot_requests": screenshots,
        "source_identities": baseline.get("source_identities", []),
    }


def _lossless_decimal_str(value: Any) -> str:
    """Deterministic, lossless decimal string for a canonical price value.

    Canonical events carry prices as exact ``Decimal`` values; the MCP
    ``CaptureToolRequest`` contract requires exact decimal strings. Render the
    value as a plain decimal string (never through a binary float) so the
    capture-request boundary is lossless — Decimals and ints render directly, and
    a defensive float path routes through ``str`` to avoid a binary expansion.
    """
    if isinstance(value, bool):
        raise RuntimeError("price value must not be boolean")
    if isinstance(value, str):
        Decimal(value)  # validate it is an exact decimal string
        return value
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return format(Decimal(str(value)), "f")
    raise RuntimeError("price value is not a supported numeric or decimal type")


def _capture_liquidity_facts(facts: Mapping[str, Any]) -> dict[str, Any]:
    """Capture-request boundary view: exact decimal string for price fields.

    Only the capture request contract is affected; the dedupe/identity fingerprint
    and the immutable baseline facts keep the canonical numeric representation.
    """
    return {**facts, "level_price": _lossless_decimal_str(facts["level_price"])}


def _liquidity_event_facts(event: Mapping[str, Any]) -> dict[str, Any]:
    fields = (
        "producer_id", "producer_revision", "event", "level_id", "level_version",
        "side", "level_price", "touch_count", "source_bar_time", "symbol", "feed",
        "anchor_timeframe",
    )
    facts = {field: event.get(field) for field in fields}
    if any(value is None for value in facts.values()):
        raise RuntimeError("LIQ event cannot supply the immutable capture facts")
    return facts


def _case_identity(event: Mapping[str, Any], generation: int) -> tuple[str, str]:
    identity = {
        "initial_canonical_event_id": str(event["canonical_event_id"]),
        "level_id": str(event["level_id"]),
        "level_version": str(event["level_version"]),
        "generation": generation,
    }
    digest = _sha(identity)
    return "case_" + digest[:32], digest


def _case_audit(conn: sqlite3.Connection, *, case_id: str | None, at: str,
                action: str, document: Mapping[str, Any]) -> None:
    conn.execute(
        "INSERT INTO project_a_case_audit(case_id,recorded_at,action,document_json) VALUES (?,?,?,?)",
        (case_id, at, action, canonical_json(dict(document))),
    )


def _case_state(conn: sqlite3.Connection, *, case_id: str, version: int, status: str,
                code: str, at: str, detail: Mapping[str, Any]) -> None:
    conn.execute(
        "INSERT INTO project_a_case_state_history(case_id,case_version,status,transition_code,recorded_at,detail_json) "
        "VALUES (?,?,?,?,?,?)",
        (case_id, version, status, code, at, canonical_json(dict(detail))),
    )


def _parse_utc_timestamp(value: str) -> datetime:
    """Parse canonical timestamp facts only as aware UTC instants."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("canonical source_bar_time must be timezone-aware")
    return parsed.astimezone(timezone.utc)


def enqueue_analysis_trigger(
    conn: sqlite3.Connection,
    *,
    canonical_event: Mapping[str, Any],
    recorded_at: datetime,
    evidence_request: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Materialise a LIQ/E1 trigger inside the ingest transaction.

    The function is deliberately side-effect free outside SQLite. Provider and
    capture work are owned by the persistent worker after commit.
    """

    event_name = str(canonical_event.get("event"))
    event_id = str(canonical_event["canonical_event_id"])
    at = utc_z(recorded_at)
    if event_name.startswith("RENKO_"):
        return project_renko_observation(conn, canonical_event=canonical_event, recorded_at=recorded_at)
    if event_name != "LIQ_TOUCH":
        return {"queued": False, "reason": "NOT_ANALYSIS_TRIGGER"}

    rejection = case_creation_rejection(canonical_event)
    if rejection is not None:
        return {"queued": False, "reason": rejection}

    liquidity_event_facts = _liquidity_event_facts(canonical_event)
    fingerprint = _sha({"liquidity_facts": liquidity_event_facts, "confirmed": True})
    level_id = str(liquidity_event_facts["level_id"])
    level_version = str(liquidity_event_facts["level_version"])
    touch_count = int(liquidity_event_facts["touch_count"])
    source_time = str(liquidity_event_facts["source_bar_time"])
    existing_event = conn.execute(
        "SELECT case_id FROM project_a_case_event_history WHERE canonical_event_id=?", (event_id,)
    ).fetchone()
    if existing_event is not None:
        case = conn.execute("SELECT * FROM project_a_cases WHERE case_id=?", (existing_event["case_id"],)).fetchone()
        return {"queued": False, "duplicate": True, "reason": "CASE_EVENT_DUPLICATE",
                "case_id": case["case_id"], "story_id": conn.execute(
                    "SELECT story_id FROM project_a_case_story_map WHERE case_id=?", (case["case_id"],)
                ).fetchone()["story_id"]}

    prior = conn.execute(
        "SELECT * FROM project_a_cases WHERE level_id=? AND level_version=? "
        "ORDER BY generation DESC LIMIT 1", (level_id, level_version),
    ).fetchone()
    supersede_prior = None
    if prior is not None:
        prior_event = conn.execute(
            "SELECT * FROM project_a_case_event_history WHERE case_id=? "
            "ORDER BY event_history_id DESC LIMIT 1", (prior["case_id"],),
        ).fetchone()
        active = prior["status"] not in CASE_TERMINAL_STATES
        if touch_count <= prior_event["touch_count"] or source_time <= prior_event["source_bar_time"]:
            same_identity = (touch_count == prior_event["touch_count"] and source_time == prior_event["source_bar_time"])
            same_facts = same_identity and fingerprint == prior_event["liquidity_fingerprint_sha256"]
            code = "CASE_EVENT_DUPLICATE" if same_facts else (
                "LIQ_RETOUCH_CONFLICT" if same_identity else "NON_MONOTONIC_LIQ_RETOUCH"
            )
            _case_audit(conn, case_id=prior["case_id"], at=at, action=code,
                        document={"canonical_event_id": event_id, "touch_count": touch_count,
                                  "source_bar_time": source_time})
            return {"queued": False, "duplicate": same_facts, "reason": code,
                    "case_id": prior["case_id"]}
        initial = conn.execute(
            "SELECT source_bar_time FROM project_a_case_event_history WHERE case_id=? AND event_kind='INITIAL_LIQ'",
            (prior["case_id"],),
        ).fetchone()
        if initial is None:
            raise RuntimeError("Case generation lacks INITIAL_LIQ history")
        initial_at = _parse_utc_timestamp(initial["source_bar_time"])
        source_at = _parse_utc_timestamp(source_time)
        if source_at < initial_at:
            _case_audit(conn, case_id=prior["case_id"], at=at, action="NON_MONOTONIC_LIQ_RETOUCH",
                        document={"canonical_event_id": event_id, "source_bar_time": source_time})
            return {"queued": False, "duplicate": False, "reason": "NON_MONOTONIC_LIQ_RETOUCH",
                    "case_id": prior["case_id"]}
        if active and source_at - initial_at <= CASE_GROUPING_WINDOW:
            next_version = int(prior["case_version"]) + 1
            conn.execute("UPDATE project_a_cases SET case_version=? WHERE case_id=?",
                         (next_version, prior["case_id"]))
            conn.execute(
                "INSERT INTO project_a_case_event_history(case_id,canonical_event_id,event_kind,touch_count,"
                "source_bar_time,liquidity_fingerprint_sha256,facts_json,recorded_at) VALUES (?,?,"
                "'LIQ_RETOUCH',?,?,?,?,?)",
                (prior["case_id"], event_id, touch_count, source_time, fingerprint,
                 canonical_json(liquidity_event_facts), at),
            )
            _case_state(conn, case_id=prior["case_id"], version=next_version, status=prior["status"],
                        code="LIQ_RETOUCH", at=at, detail={"canonical_event_id": event_id})
            _case_audit(conn, case_id=prior["case_id"], at=at, action="LIQ_RETOUCH_APPLIED",
                        document={"canonical_event_id": event_id, "case_version": next_version})
            story_id = conn.execute("SELECT story_id FROM project_a_case_story_map WHERE case_id=?",
                                    (prior["case_id"],)).fetchone()["story_id"]
            return {"queued": False, "retouched": True, "reason": "LIQ_RETOUCH_APPLIED",
                    "case_id": prior["case_id"], "story_id": story_id, "case_version": next_version}
        generation = int(prior["generation"]) + 1
        # A Jones-closed Case simply starts a later generation; only a still
        # open Case receives the durable supersession relationship.
        if active:
            supersede_prior = prior
    else:
        generation = 1

    case_id, identity_sha256 = _case_identity(canonical_event, generation)
    story_id = _digest("story_", case_id)
    stage = "LIQ_BASELINE"
    capture_scope = "FULL_BASELINE"
    e1_count = 0
    parent_analysis_id = None
    context = {
        "story": {"story_id": story_id, "case_id": case_id, "symbol": "XAUUSD", "feed": "ICMARKETS"},
        "latest_materialised_state": None,
        "prior_analysis_summaries": [],
        "big_picture": {"symbol": "XAUUSD", "feed": "ICMARKETS", "status": "TO_BE_CAPTURED"},
    }
    effective_evidence_request = dict(evidence_request or {})

    analysis_id = _digest("analysis_", story_id, event_id, stage, str(e1_count))
    job_id = _digest("job_", analysis_id)
    request_context = {
        "schema_version": "project_a.analysis_job/1.0",
        "story_id": story_id,
        "analysis_id": analysis_id,
        "parent_analysis_id": parent_analysis_id,
        "stage": stage,
        "e1_count": e1_count,
        "canonical_event": dict(canonical_event),
        "story_memory": context,
        "capture": {
            "scope": capture_scope,
            "mode": "MCP_STRUCTURED_READS_AND_SCREENSHOTS",
            "accepted_request": effective_evidence_request,
            "liquidity_event_facts": _capture_liquidity_facts(liquidity_event_facts),
        },
        "trajectory": trajectory_template(event_received_at=at, case_loaded_or_created_at=at),
        "safety": {
            "symbol": "XAUUSD", "mode": "SHADOW", "execution_environment": "MT5_DEMO",
            "live_execution": False, "order_placement": False, "broker": False,
            "mt5_connection": False, "writers": False,
        },
    }
    context_json = canonical_json(request_context)
    conn.execute(
        "INSERT INTO project_a_cases(case_id,identity_sha256,generation,initial_canonical_event_id,"
        "level_id,level_version,symbol,feed,opened_at,status,case_version,created_at) "
        "VALUES (?,?,?,?,?,?,? ,? ,?,'BASELINE_PENDING',1,?)",
        (case_id, identity_sha256, generation, event_id, level_id, level_version, "XAUUSD", "ICMARKETS",
         at, at),
    )
    conn.execute(
        "INSERT INTO project_a_analysis_stories(story_id,liquidity_event_id,symbol,feed,"
        "created_at,mode,execution_environment,live_execution,order_placement) "
        "VALUES (?,?,?,?,?,'SHADOW','MT5_DEMO',0,0)",
        (story_id, event_id, "XAUUSD", "ICMARKETS", at),
    )
    conn.execute("INSERT INTO project_a_case_story_map(case_id,story_id,mapped_at) VALUES (?,?,?)",
                 (case_id, story_id, at))
    _audit(conn, at=at, action="STORY_CREATED", story_id=story_id,
           document={"liquidity_event_id": event_id, "case_id": case_id, "e1_count": 0})
    conn.execute(
        "INSERT INTO project_a_analysis_jobs(job_id,analysis_id,story_id,canonical_event_id,"
        "parent_analysis_id,stage,e1_count,requested_at,capture_scope,evidence_acquisition_mode,"
        "request_context_json,request_context_sha256,provider_tools_enabled,writer_enabled,"
        "broker_enabled,order_enabled) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,0,0,0,0)",
        (job_id, analysis_id, story_id, event_id, parent_analysis_id, stage, e1_count, at,
         capture_scope, "MCP_STRUCTURED_READS_AND_SCREENSHOTS", context_json,
         hashlib.sha256(context_json.encode("utf-8")).hexdigest()),
    )
    conn.execute(
        "INSERT INTO project_a_analysis_job_status_history(job_id,status,recorded_at) "
        "VALUES (?,'PENDING_CAPTURE',?)", (job_id, at),
    )
    conn.execute(
        "INSERT INTO project_a_case_event_history(case_id,canonical_event_id,event_kind,touch_count,"
        "source_bar_time,liquidity_fingerprint_sha256,facts_json,recorded_at) VALUES (?,?,'INITIAL_LIQ',?,?,?,?,?)",
        (case_id, event_id, touch_count, source_time, fingerprint, canonical_json(liquidity_event_facts), at),
    )
    conn.execute(
        "INSERT INTO project_a_case_baselines(case_id,initial_canonical_event_id,liquidity_fingerprint_sha256,"
        "liquidity_facts_json,baseline_analysis_id,baseline_job_id,bound_at) VALUES (?,?,?,?,?,?,?)",
        (case_id, event_id, fingerprint, canonical_json(liquidity_event_facts), analysis_id, job_id, at),
    )
    _case_state(conn, case_id=case_id, version=1, status="BASELINE_PENDING", code="CASE_CREATED", at=at,
                detail={"initial_canonical_event_id": event_id, "closure": "JONES_ENTERED_OR_SKIPPED"})
    _case_audit(conn, case_id=case_id, at=at, action="CASE_CREATED",
                document={"generation": generation, "initial_canonical_event_id": event_id})
    if supersede_prior is not None:
        prior_version = int(supersede_prior["case_version"]) + 1
        conn.execute("UPDATE project_a_cases SET case_version=? WHERE case_id=?",
                     (prior_version, supersede_prior["case_id"]))
        conn.execute(
            "INSERT INTO project_a_case_supersessions(prior_case_id,successor_case_id,trigger_canonical_event_id,"
            "superseded_at,window_seconds) VALUES (?,?,?,?,?)",
            (supersede_prior["case_id"], case_id, event_id, at, int(CASE_GROUPING_WINDOW.total_seconds())),
        )
        _case_state(conn, case_id=supersede_prior["case_id"], version=prior_version,
                    status="SUPERSEDED", code="CASE_SUPERSEDED", at=at,
                    detail={"successor_case_id": case_id, "trigger_canonical_event_id": event_id,
                            "window_seconds": int(CASE_GROUPING_WINDOW.total_seconds())})
        _case_audit(conn, case_id=supersede_prior["case_id"], at=at, action="CASE_SUPERSEDED",
                    document={"successor_case_id": case_id, "trigger_canonical_event_id": event_id})
    _audit(
        conn, at=at, action="ANALYSIS_JOB_QUEUED", story_id=story_id, job_id=job_id,
        document={"analysis_id": analysis_id, "stage": stage, "e1_count": e1_count,
                  "parent_analysis_id": parent_analysis_id, "capture_scope": capture_scope},
    )
    recover_renko_quarantine(conn, at=recorded_at)
    return {"queued": True, "case_id": case_id, "generation": generation, "story_id": story_id,
            "job_id": job_id, "analysis_id": analysis_id, "stage": stage, "e1_count": e1_count}


RENKO_REORDER_GRACE_SECONDS = 10
QUARANTINE_SWEEP_LIMIT_PER_TICK = 64


def _renko_facts(event: Mapping[str, Any]) -> dict[str, Any]:
    required = ("canonical_event_id", "event", "producer_id", "producer_revision", "symbol", "feed",
                "timeframe", "source_bar_time", "confirmed")
    facts = {key: event.get(key) for key in required}
    if (facts["event"] not in RENKO_MATERIAL_EVENTS or facts["producer_id"] != "RENKO_V3_SNIPER"
            or str(facts["producer_revision"]) != "1" or facts["symbol"] != "XAUUSD"
            or facts["feed"] != "ICMARKETS" or facts["timeframe"] != "5s"
            or facts["confirmed"] is not True or not isinstance(facts["source_bar_time"], str)):
        raise RuntimeError("RENKO_OBSERVATION_NOT_AUTHORIZED")
    return facts


def _renko_state(conn: sqlite3.Connection, observation_id: str, *, status: str, at: str,
                 detail: Mapping[str, Any]) -> None:
    conn.execute(
        "INSERT INTO project_a_renko_observation_state_history(observation_id,status,recorded_at,detail_json) "
        "VALUES (?,?,?,?)", (observation_id, status, at, canonical_json(dict(detail)))
    )


def _eligible_cases_for_renko(conn: sqlite3.Connection, source_bar_time: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT c.*,m.story_id,h.source_bar_time AS liq_source_bar_time FROM project_a_cases c "
        "JOIN project_a_case_story_map m ON m.case_id=c.case_id "
        "JOIN project_a_case_event_history h ON h.case_id=c.case_id AND h.event_kind='INITIAL_LIQ' "
        "LEFT JOIN project_a_case_supersessions ss ON ss.prior_case_id=c.case_id "
        "WHERE c.symbol='XAUUSD' AND c.feed='ICMARKETS' AND c.status!='CLOSED' AND ss.prior_case_id IS NULL "
        "AND h.source_bar_time < ? ORDER BY h.source_bar_time,c.case_id", (source_bar_time,)
    ).fetchall()


def _queue_e1_review(conn: sqlite3.Connection, *, case: sqlite3.Row, observation: sqlite3.Row,
                     at: str) -> tuple[str, str, int]:
    previous_count = conn.execute(
        "SELECT COUNT(*) FROM project_a_case_renko_projections WHERE case_id=? AND event_name='RENKO_E1'",
        (case["case_id"],),
    ).fetchone()[0]
    e1_count = int(previous_count) + 1
    before = int(case["case_version"])
    after = before + 1
    conn.execute("UPDATE project_a_cases SET case_version=? WHERE case_id=?", (after, case["case_id"]))
    baseline = conn.execute(
        "SELECT b.baseline_analysis_id,j.request_context_json FROM project_a_case_baselines b "
        "JOIN project_a_analysis_jobs j ON j.job_id=b.baseline_job_id WHERE b.case_id=?", (case["case_id"],)
    ).fetchone()
    if baseline is None:
        raise RuntimeError("E1 requires an immutable Case baseline")
    baseline_context = json.loads(baseline["request_context_json"])
    parent = _latest_result(conn, case["story_id"])
    parent_id = parent["analysis_id"] if parent else None
    analysis_id = _digest("analysis_", case["story_id"], observation["canonical_event_id"], "E1_DELTA", str(e1_count))
    job_id = _digest("job_", analysis_id)
    story_memory, memory_health = _story_memory(conn, case["story_id"])
    _record_story_memory_health(conn, case["story_id"], memory_health, at=at)
    accepted_request = _e1_delta_evidence_request(conn, case["story_id"])
    request_context = {
        "schema_version": "project_a.analysis_job/1.0",
        "story_id": case["story_id"], "case_id": case["case_id"],
        "observation_id": observation["observation_id"],
        "baseline_analysis_id": baseline["baseline_analysis_id"],
        "analysis_id": analysis_id, "parent_analysis_id": parent_id,
        "stage": "E1_DELTA", "e1_count": e1_count,
        "canonical_event": json.loads(observation["event_json"]),
        "story_memory": story_memory,
        "capture": {"scope": "BOUNDED_DELTA", "mode": "MCP_STRUCTURED_READS_AND_SCREENSHOTS",
                    "accepted_request": accepted_request,
                    "liquidity_event_facts": baseline_context["capture"]["liquidity_event_facts"]},
        "trajectory": trajectory_template(event_received_at=at, case_loaded_or_created_at=at),
        "safety": {"symbol": "XAUUSD", "mode": "SHADOW", "execution_environment": "MT5_DEMO",
                   "live_execution": False, "order_placement": False, "broker": False,
                   "mt5_connection": False, "writers": False},
    }
    context_json = canonical_json(request_context)
    conn.execute(
        "INSERT INTO project_a_analysis_jobs(job_id,analysis_id,story_id,canonical_event_id,parent_analysis_id,"
        "stage,e1_count,requested_at,capture_scope,evidence_acquisition_mode,request_context_json,"
        "request_context_sha256,provider_tools_enabled,writer_enabled,broker_enabled,order_enabled) "
        "VALUES (?,?,?,?,?,?,?,?,'BOUNDED_DELTA','MCP_STRUCTURED_READS_AND_SCREENSHOTS',?,?,0,0,0,0)",
        (job_id, analysis_id, case["story_id"], observation["canonical_event_id"], parent_id, "E1_DELTA",
         e1_count, at, context_json, hashlib.sha256(context_json.encode("utf-8")).hexdigest()),
    )
    conn.execute("INSERT INTO project_a_analysis_job_status_history(job_id,status,recorded_at) VALUES (?,'PENDING_CAPTURE',?)", (job_id, at))
    _case_state(conn, case_id=case["case_id"], version=after, status=case["status"], code="RENKO_E1_PROJECTED",
                at=at, detail={"observation_id": observation["observation_id"], "e1_count": e1_count})
    _audit(conn, at=at, action="ANALYSIS_JOB_QUEUED", story_id=case["story_id"], job_id=job_id,
           document={"case_id": case["case_id"], "observation_id": observation["observation_id"],
                     "stage": "E1_DELTA", "e1_count": e1_count, "parent_analysis_id": parent_id})
    return job_id, analysis_id, e1_count


def _project_observation(conn: sqlite3.Connection, observation: sqlite3.Row, *, at: str) -> int:
    cases = _eligible_cases_for_renko(conn, observation["source_bar_time"])
    for case in cases:
        existing = conn.execute("SELECT 1 FROM project_a_case_renko_projections WHERE case_id=? AND observation_id=?",
                                (case["case_id"], observation["observation_id"])).fetchone()
        if existing:
            continue
        if observation["event_name"] == "RENKO_E1":
            job_id, analysis_id, e1_count = _queue_e1_review(conn, case=case, observation=observation, at=at)
            disposition, after = "E1_REVIEW_QUEUED", int(case["case_version"]) + 1
        else:
            job_id, analysis_id, e1_count = None, None, 0
            disposition, after = "CONTEXT_ONLY", int(case["case_version"])
        projection_id = _digest("renko_projection_", case["case_id"], observation["observation_id"])
        conn.execute(
            "INSERT INTO project_a_case_renko_projections(projection_id,case_id,observation_id,event_name,"
            "case_version_before,case_version_after,e1_count,disposition,review_job_id,projected_at,detail_json) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (projection_id, case["case_id"], observation["observation_id"], observation["event_name"],
             int(case["case_version"]), after, e1_count, disposition, job_id, at,
             canonical_json({"analysis_id": analysis_id, "source_bar_time": observation["source_bar_time"]})),
        )
        _case_audit(conn, case_id=case["case_id"], at=at, action="RENKO_OBSERVATION_PROJECTED",
                    document={"observation_id": observation["observation_id"], "event": observation["event_name"],
                              "disposition": disposition})
    return len(cases)


def _pending_reorder_observations(conn: sqlite3.Connection, *, limit: int | None) -> list[sqlite3.Row]:
    # Oldest eligible pending observations first, to prevent starvation.
    query = (
        "SELECT o.* FROM project_a_renko_observations o JOIN project_a_renko_observation_state_history s "
        "ON s.state_id=(SELECT MAX(s2.state_id) FROM project_a_renko_observation_state_history s2 "
        "WHERE s2.observation_id=o.observation_id) WHERE s.status='PENDING_REORDER' "
        "ORDER BY o.received_at,o.observation_id"
    )
    params: tuple[Any, ...] = ()
    if limit is not None:
        query += " LIMIT ?"
        params = (int(limit),)
    return conn.execute(query, params).fetchall()


def recover_renko_quarantine(conn: sqlite3.Connection, *, at: datetime,
                             limit: int | None = None) -> dict[str, int]:
    """Bounded, transactional, idempotent reorder recovery.

    Processes at most ``limit`` oldest pending observations (unbounded when
    ``None``). Each observation that gains an eligible prior LIQ within the
    10-second grace projects normally; one still without a prior LIQ past the
    grace becomes ``ORPHAN_NO_PRIOR_LIQ``. Re-querying the latest state inside the
    single writer transaction makes concurrent sweeps safe: a second worker sees
    the already-PROJECTED/ORPHANED disposition and skips it.
    """
    at_text = utc_z(at)
    rows = _pending_reorder_observations(conn, limit=limit)
    projected = orphaned = scanned = 0
    for observation in rows:
        scanned += 1
        count = _project_observation(conn, observation, at=at_text)
        if count:
            _renko_state(conn, observation["observation_id"], status="PROJECTED", at=at_text,
                         detail={"case_count": count, "recovered": True})
            projected += 1
            continue
        receipt = datetime.fromisoformat(observation["received_at"].replace("Z", "+00:00"))
        if at.astimezone(timezone.utc) >= receipt + timedelta(seconds=RENKO_REORDER_GRACE_SECONDS):
            _renko_state(conn, observation["observation_id"], status="ORPHAN_NO_PRIOR_LIQ", at=at_text,
                         detail={"reason": "NO_PRIOR_ELIGIBLE_LIQ_WITHIN_REORDER_GRACE"})
            orphaned += 1
    return {"projected": projected, "orphaned": orphaned, "scanned": scanned}


def _quarantine_pending_stats(conn: sqlite3.Connection, *, at: datetime) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT o.received_at FROM project_a_renko_observations o "
        "JOIN project_a_renko_observation_state_history s "
        "ON s.state_id=(SELECT MAX(s2.state_id) FROM project_a_renko_observation_state_history s2 "
        "WHERE s2.observation_id=o.observation_id) WHERE s.status='PENDING_REORDER' "
        "ORDER BY o.received_at LIMIT 1"
    ).fetchone()
    pending = conn.execute(
        "SELECT COUNT(*) FROM project_a_renko_observations o "
        "JOIN project_a_renko_observation_state_history s "
        "ON s.state_id=(SELECT MAX(s2.state_id) FROM project_a_renko_observation_state_history s2 "
        "WHERE s2.observation_id=o.observation_id) WHERE s.status='PENDING_REORDER'"
    ).fetchone()[0]
    oldest_age = None
    if rows is not None:
        receipt = datetime.fromisoformat(rows["received_at"].replace("Z", "+00:00"))
        oldest_age = max(0.0, (at.astimezone(timezone.utc) - receipt).total_seconds())
    return {"pending_reorder": int(pending), "oldest_pending_age_seconds": oldest_age}


def _record_sweep_health(conn: sqlite3.Connection, *, worker_id: str, at: str, counts: Mapping[str, int],
                         success: bool, failure_code: str | None = None) -> None:
    conn.execute(
        "INSERT INTO project_a_quarantine_sweep_health(worker_id,last_attempt_at,last_success_at,"
        "last_failure_at,last_failure_code,last_projected,last_orphaned,last_scanned) "
        "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(worker_id) DO UPDATE SET "
        "last_attempt_at=excluded.last_attempt_at,"
        "last_success_at=CASE WHEN ? THEN excluded.last_attempt_at ELSE project_a_quarantine_sweep_health.last_success_at END,"
        "last_failure_at=CASE WHEN ? THEN project_a_quarantine_sweep_health.last_failure_at ELSE excluded.last_attempt_at END,"
        "last_failure_code=CASE WHEN ? THEN project_a_quarantine_sweep_health.last_failure_code ELSE excluded.last_failure_code END,"
        "last_projected=excluded.last_projected,last_orphaned=excluded.last_orphaned,last_scanned=excluded.last_scanned",
        (worker_id, at, at if success else None, None if success else at,
         None if success else failure_code,
         int(counts.get("projected", 0)), int(counts.get("orphaned", 0)), int(counts.get("scanned", 0)),
         success, success, success),
    )


def project_renko_observation(conn: sqlite3.Connection, *, canonical_event: Mapping[str, Any],
                              recorded_at: datetime) -> dict[str, Any]:
    facts = _renko_facts(canonical_event)
    at = utc_z(recorded_at)
    event_id = str(facts["canonical_event_id"])
    existing = conn.execute("SELECT observation_id FROM project_a_renko_observations WHERE canonical_event_id=?", (event_id,)).fetchone()
    if existing:
        return {"queued": False, "duplicate": True, "reason": "RENKO_OBSERVATION_DUPLICATE",
                "observation_id": existing["observation_id"]}
    observation_id = _digest("renko_observation_", event_id)
    payload = dict(canonical_event)
    conn.execute(
        "INSERT INTO project_a_renko_observations(observation_id,canonical_event_id,event_name,symbol,feed,timeframe,"
        "source_bar_time,received_at,evidence_sha256,event_json) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (observation_id, event_id, facts["event"], facts["symbol"], facts["feed"], facts["timeframe"],
         facts["source_bar_time"], at, _sha(payload), canonical_json(payload)),
    )
    observation = conn.execute("SELECT * FROM project_a_renko_observations WHERE observation_id=?", (observation_id,)).fetchone()
    projected = _project_observation(conn, observation, at=at)
    if projected:
        _renko_state(conn, observation_id, status="PROJECTED", at=at, detail={"case_count": projected, "recovered": False})
        return {"queued": facts["event"] == "RENKO_E1", "observation_id": observation_id, "case_count": projected}
    _renko_state(conn, observation_id, status="PENDING_REORDER", at=at,
                 detail={"grace_seconds": RENKO_REORDER_GRACE_SECONDS})
    return {"queued": False, "observation_id": observation_id, "reason": "PENDING_REORDER"}


@dataclass(frozen=True)
class CapturedEvidence:
    manifest: dict[str, Any]
    structured_evidence: dict[str, Any]
    images: tuple[dict[str, Any], ...] = ()

    def validate(self) -> None:
        required = {
            "status": "COMPLETED", "symbol": "XAUUSD", "feed": "ICMARKETS",
            "structured_reads_complete": True,
            "screenshots_complete": True, "capture_method": "MCP",
        }
        if any(self.manifest.get(key) != value for key, value in required.items()):
            raise ValueError("capture manifest is incomplete or outside approved authority")
        freshness = self.manifest.get("evidence_freshness")
        # Historical MIXED manifests predate the split; retain them as numeric
        # FRESH / visual UNVERIFIED rather than manufacturing visual freshness.
        numeric = self.manifest.get("numeric_evidence_freshness", "FRESH" if freshness in {"FRESH", "MIXED"} else None)
        visual = self.manifest.get("visual_evidence_freshness", "UNVERIFIED")
        if freshness not in {"FRESH", "MIXED"} or numeric != "FRESH" or visual not in {"UNVERIFIED", "ATTESTED"}:
            raise ValueError("capture freshness contract is invalid")
        for key in ("job_id", "stage", "capture_scope", "source_event_id", "captured_at"):
            if not isinstance(self.manifest.get(key), str) or not self.manifest[key]:
                raise ValueError(f"capture manifest {key} binding is required")
        request_hash = self.manifest.get("capture_request_sha256")
        if (
            not isinstance(request_hash, str) or len(request_hash) != 64
            or any(character not in "0123456789abcdef" for character in request_hash)
        ):
            raise ValueError("capture request SHA-256 binding is required")
        try:
            captured_at = self.manifest["captured_at"]
            if not captured_at.endswith("Z"):
                raise ValueError
            datetime.fromisoformat(captured_at[:-1] + "+00:00")
        except (AttributeError, TypeError, ValueError) as exc:
            raise ValueError("capture timestamp must be RFC3339 UTC") from exc
        if not isinstance(self.structured_evidence, dict) or not self.structured_evidence:
            raise ValueError("structured MCP evidence is required")
        if not self.images:
            raise ValueError("at least one MCP screenshot is required")
        for image in self.images:
            if set(image) != {"evidence_id", "path", "media_type", "sha256"}:
                raise ValueError("image manifest fields are invalid")
            path = Path(image["path"])
            if image["media_type"] not in {"image/png", "image/jpeg", "image/webp"}:
                raise ValueError("image media type is not approved")
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != image["sha256"]:
                raise ValueError("image evidence hash mismatch")
            data = path.read_bytes()
            signature_valid = (
                image["media_type"] == "image/png" and data.startswith(b"\x89PNG\r\n\x1a\n")
                or image["media_type"] == "image/jpeg" and data.startswith(b"\xff\xd8\xff")
                or image["media_type"] == "image/webp"
                and len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
            )
            if not signature_valid:
                raise ValueError("image bytes do not match the declared media type")


def _parse_capture_time(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError(f"{field} must be RFC3339 UTC")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ValueError(f"{field} must be RFC3339 UTC") from exc
    return parsed.astimezone(timezone.utc)


def _validate_source_time_field(value: Any, field: str, timeframes: list[str]) -> None:
    if isinstance(value, dict):
        if set(value) != set(timeframes):
            raise ValueError(f"{field} must contain the exact requested timeframe keys")
        for timeframe in timeframes:
            _parse_capture_time(value[timeframe], f"{field}.{timeframe}")
        return
    if len(timeframes) != 1:
        raise ValueError(f"{field} must contain the exact requested timeframe keys")
    _parse_capture_time(value, field)


def _validate_capture_results(evidence: CapturedEvidence, capture_request: dict, at: datetime) -> None:
    def verified_source(requested: Any, actual: Any) -> bool:
        if not isinstance(requested, dict) or not isinstance(actual, dict):
            return False
        policy_fields = (
            "role", "port", "layout_id", "symbol", "feed", "timeframes", "chart_types"
        )
        target = actual.get("target_id")
        return (
            set(actual) == set(requested)
            and all(actual.get(key) == requested.get(key) for key in policy_fields)
            and isinstance(target, str) and target
            and not target.startswith("UNBOUND_REQUIRES_PREFLIGHT:")
        )

    top_level = set(evidence.structured_evidence)
    if top_level not in (
        {"structured_read_results", "screenshot_results"},
        {
            "structured_read_results", "screenshot_results",
            "supplemental_9222_provenance",
        },
    ):
        raise ValueError("structured evidence contains unrequested top-level fields")
    provenance = evidence.structured_evidence.get("supplemental_9222_provenance")
    if provenance is not None:
        expected_provenance_fields = {
            "registry_version", "script_id", "script_version", "script_sha256",
            "vendor_package", "vendor_commit", "vendor_usage", "observed_at",
            "bindings",
        }
        if (
            not isinstance(provenance, dict)
            or set(provenance) != expected_provenance_fields
            or provenance.get("registry_version") != "project_a.9222_registry/1.1"
            or provenance.get("script_id") != "tradingview_read_state"
            or provenance.get("script_version") != "1.1"
            or not isinstance(provenance.get("script_sha256"), str)
            or len(provenance["script_sha256"]) != 64
            or provenance.get("vendor_package") != "tradingview-mcp@1.0.0"
            or provenance.get("vendor_commit") != "4795784a19dd64ff4e2649d2499a536b01bd2d68"
            or provenance.get("vendor_usage") != "CONCEPTUAL_REFERENCE_NOT_RUNTIME_DEPENDENCY"
            or not isinstance(provenance.get("bindings"), list)
        ):
            raise ValueError("supplemental 9222 provenance is invalid")
        _parse_capture_time(
            provenance.get("observed_at"), "supplemental_9222_provenance.observed_at"
        )
    captured_at = _parse_capture_time(evidence.manifest["captured_at"], "captured_at")
    age = at.astimezone(timezone.utc) - captured_at
    if not timedelta(seconds=-5) <= age <= timedelta(minutes=5):
        raise ValueError("capture timestamp is outside the five-minute completion window")
    requested_reads = {
        item["request_id"]: item for item in capture_request.get("accepted_request", {}).get(
            "structured_reads", []
        )
    }
    results = evidence.structured_evidence.get("structured_read_results")
    if not isinstance(results, list) or any(not isinstance(item, dict) for item in results):
        raise ValueError("structured_read_results must be a list of objects")
    result_by_id = {item.get("request_id"): item for item in results}
    if len(result_by_id) != len(results) or set(result_by_id) != set(requested_reads):
        raise ValueError("structured read result IDs do not match the accepted request")
    for request_id, request in requested_reads.items():
        result = result_by_id[request_id]
        status = result.get("status")
        if status == "UNAVAILABLE" and request.get("required") is False:
            if set(result) != {"request_id", "status", "reason"}:
                raise ValueError(f"optional read {request_id} unavailable result has extra fields")
            continue
        expected_result_fields = {
            "request_id", "status", "source", "read_kind", "timeframes",
            "closed_bars_only", "indicator_parameters", "fields", "observed_at",
            "closed_bars_only_verified", "target_binding_verified",
        }
        if set(result) != expected_result_fields:
            raise ValueError(f"structured read {request_id} result fields are not exact")
        if status != "COMPLETED":
            raise ValueError(f"required structured read {request_id} is incomplete")
        exact_fields = {
            "read_kind": request.get("read_kind"),
            "timeframes": request.get("timeframes"),
            "closed_bars_only": request.get("closed_bars_only"),
            "indicator_parameters": request.get("indicator_parameters"),
        }
        if any(result.get(key) != value for key, value in exact_fields.items()):
            raise ValueError(f"structured read {request_id} source policy mismatch")
        if not verified_source(request.get("source"), result.get("source")):
            raise ValueError(f"structured read {request_id} live target binding mismatch")
        if result.get("target_binding_verified") is not True:
            raise ValueError(f"structured read {request_id} target binding is unverified")
        fields = result.get("fields")
        if not isinstance(fields, dict) or set(request.get("fields", [])) != set(fields):
            raise ValueError(f"structured read {request_id} omitted required fields")
        observed_at = _parse_capture_time(result.get("observed_at"), f"{request_id}.observed_at")
        observed_age = captured_at - observed_at
        if not timedelta(seconds=-5) <= observed_age <= timedelta(minutes=5):
            raise ValueError(f"structured read {request_id} observation is stale")
        for time_field in ("source_time", "source_bar_time"):
            if time_field in request.get("fields", []):
                _validate_source_time_field(
                    fields.get(time_field), f"{request_id}.{time_field}",
                    list(request.get("timeframes", [])),
                )
        if "confirmed" in request.get("fields", []) and fields.get("confirmed") is not True:
            raise ValueError(f"structured read {request_id} is not confirmed")
        if "symbol" in request.get("fields", []) and fields.get("symbol") != request["source"]["symbol"]:
            raise ValueError(f"structured read {request_id} symbol mismatch")
        if "feed" in request.get("fields", []) and fields.get("feed") != request["source"]["feed"]:
            raise ValueError(f"structured read {request_id} feed mismatch")
        if request.get("read_kind") == "CURRENT_FORMING_PRICE":
            event_facts = capture_request.get("liquidity_event_facts")
            if not isinstance(event_facts, dict):
                raise ValueError(f"structured read {request_id} omitted immutable LIQ facts")
            expected_quote_identity = {
                "quote_source": "TradingViewApi.mainSeries.quotes",
                "quote_provider_id": "icmarkets",
                "quote_source_symbol": (
                    f"{request['source']['feed']}:{request['source']['symbol']}"
                ),
                "quote_source_feed": request["source"]["feed"],
            }
            if any(fields.get(key) != value for key, value in expected_quote_identity.items()):
                raise ValueError(f"structured read {request_id} quote authority mismatch")
            quote_values = {
                key: fields.get(key) for key in ("market_price", "bid", "ask", "spread")
            }
            if any(
                not isinstance(value, (int, float))
                or isinstance(value, bool)
                or not math.isfinite(value)
                for value in quote_values.values()
            ):
                raise ValueError(f"structured read {request_id} quote values are not finite")
            if (
                quote_values["market_price"] <= 0
                or quote_values["bid"] <= 0
                or quote_values["ask"] <= 0
            ):
                raise ValueError(f"structured read {request_id} quote values are not positive")
            if quote_values["ask"] < quote_values["bid"]:
                raise ValueError(f"structured read {request_id} quote ask is below bid")
            if quote_values["spread"] != quote_values["ask"] - quote_values["bid"]:
                raise ValueError(f"structured read {request_id} quote spread is not exact")
            atr = fields.get("atr")
            normalized_spread = fields.get("normalized_spread")
            if (
                not isinstance(atr, (int, float))
                or isinstance(atr, bool)
                or not math.isfinite(atr)
                or atr <= 0
                or fields.get("atr_period") != 14
                or fields.get("atr_method") != "SMA_TRUE_RANGE_14_CONFIRMED_5M_BARS"
                or not isinstance(normalized_spread, (int, float))
                or isinstance(normalized_spread, bool)
                or not math.isfinite(normalized_spread)
                or normalized_spread != quote_values["spread"] / atr
            ):
                raise ValueError(f"structured read {request_id} ATR or normalized spread is invalid")
            quote_at = _parse_capture_time(fields.get("source_time"), f"{request_id}.source_time")
            quote_age = captured_at - quote_at
            if not timedelta(seconds=-5) <= quote_age <= timedelta(seconds=240):
                raise ValueError(f"structured read {request_id} quote timestamp is stale")
            atr_at = _parse_capture_time(
                fields.get("atr_source_time"), f"{request_id}.atr_source_time"
            )
            if not timedelta(seconds=-5) <= captured_at - atr_at <= timedelta(minutes=15):
                raise ValueError(f"structured read {request_id} ATR source is stale")
            expected_liquidity = {
                "liquidity_level_id": event_facts.get("level_id"),
                "liquidity_level_version": event_facts.get("level_version"),
                "liquidity_level_side": event_facts.get("side"),
                "liquidity_event_timestamp": event_facts.get("source_bar_time"),
                "liquidity_producer_id": event_facts.get("producer_id"),
                "liquidity_producer_revision": event_facts.get("producer_revision"),
                "distance_reference_side": event_facts.get("side"),
            }
            if any(fields.get(key) != value for key, value in expected_liquidity.items()):
                raise ValueError(f"structured read {request_id} LIQ event facts mismatch")
            expected_touch = event_facts.get("touch_count")
            actual_touch = fields.get("liquidity_touch_count")
            if (
                not isinstance(expected_touch, int)
                or isinstance(expected_touch, bool)
                or expected_touch < 1
                or not isinstance(actual_touch, int)
                or isinstance(actual_touch, bool)
                or actual_touch != expected_touch
            ):
                raise ValueError(f"structured read {request_id} LIQ touch count is invalid")
            try:
                expected_level_price = float(event_facts["level_price"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"structured read {request_id} LIQ price is invalid") from exc
            actual_level_price = fields.get("liquidity_level_price")
            if (
                not isinstance(actual_level_price, (int, float))
                or isinstance(actual_level_price, bool)
                or not math.isfinite(actual_level_price)
                or actual_level_price != expected_level_price
            ):
                raise ValueError(f"structured read {request_id} LIQ price mismatch")
            side = event_facts.get("side")
            if side not in {"ASK", "BID"}:
                raise ValueError(f"structured read {request_id} LIQ side is invalid")
            reference = quote_values["ask"] if side == "ASK" else quote_values["bid"]
            expected_distance = (
                expected_level_price - reference
                if side == "ASK"
                else reference - expected_level_price
            )
            distance_values = (
                fields.get("distance_reference_price"),
                fields.get("distance_to_level"),
                fields.get("distance_atr"),
            )
            if (
                any(
                    not isinstance(value, (int, float))
                    or isinstance(value, bool)
                    or not math.isfinite(value)
                    for value in distance_values
                )
                or
                fields.get("distance_reference_price") != reference
                or fields.get("distance_to_level") != expected_distance
                or fields.get("distance_atr") != expected_distance / atr
            ):
                raise ValueError(f"structured read {request_id} LIQ distance is invalid")
        if request.get("closed_bars_only") and result.get("closed_bars_only_verified") is not True:
            raise ValueError(f"structured read {request_id} did not attest closed bars")
    screenshot_requests = capture_request.get("accepted_request", {}).get("screenshot_requests", [])
    screenshot_by_id = {item["request_id"]: item for item in screenshot_requests}
    required_ids = {item["request_id"] for item in screenshot_requests if item.get("required", True)}
    optional_ids = {item["request_id"] for item in screenshot_requests if not item.get("required", True)}
    actual_ids = {item["evidence_id"] for item in evidence.images}
    if not required_ids <= actual_ids or not actual_ids <= required_ids | optional_ids:
        raise ValueError("MCP screenshot evidence IDs do not match the accepted request")
    screenshot_results = evidence.structured_evidence.get("screenshot_results")
    if not isinstance(screenshot_results, list) or any(
        not isinstance(item, dict) for item in screenshot_results
    ):
        raise ValueError("screenshot_results must be a list of objects")
    screenshot_result_by_id = {item.get("request_id"): item for item in screenshot_results}
    if len(screenshot_result_by_id) != len(screenshot_results) or set(screenshot_result_by_id) != actual_ids:
        raise ValueError("screenshot result IDs do not match returned image evidence")
    for request_id, result in screenshot_result_by_id.items():
        request = screenshot_by_id[request_id]
        legacy_fields = {"request_id", "status", "source", "observed_at", "target_binding_verified"}
        attested_fields = {"request_id", "status", "source", "captured_at", "pre_render_observed_at",
                           "pre_render_last_bar_at", "post_render_observed_at", "post_render_last_bar_at",
                           "visual_evidence_freshness", "target_binding_verified"}
        if set(result) != legacy_fields and set(result) != attested_fields:
            raise ValueError(f"screenshot {request_id} result fields are not exact")
        if (
            result.get("status") != "COMPLETED"
            or result.get("target_binding_verified") is not True
            or not verified_source(request.get("source"), result.get("source"))
        ):
            raise ValueError(f"screenshot {request_id} source binding is unverified")
        if set(result) == legacy_fields:
            # Old immutable captures do not gain a false visual-freshness claim.
            continue
        if result.get("visual_evidence_freshness") == "STALE":
            raise ValueError(f"screenshot {request_id} is stale")
        for field in ("captured_at", "pre_render_observed_at", "pre_render_last_bar_at",
                      "post_render_observed_at", "post_render_last_bar_at"):
            _parse_capture_time(result.get(field), f"{request_id}.{field}")
        if _parse_capture_time(result["post_render_observed_at"], "post") < _parse_capture_time(result["pre_render_observed_at"], "pre"):
            raise ValueError(f"screenshot {request_id} render attestation is non-monotonic")


class AnalysisStore:
    def __init__(self, path: str | Path, *, now: datetime | None = None):
        self.database = ProjectADatabase(require_case_database(path, surface="AnalysisStore"))
        applied = utc_z(now or datetime.now(timezone.utc))
        self.database.migrate(applied)
        conn = self.database.connect()
        try:
            ensure_schema(conn, applied)
            ensure_runtime_attestation_schema(conn)
            ensure_routing_ledger_schema(conn)
            ensure_case_schema(conn, applied)
            ensure_outcome_schema(conn)
            ensure_position_schema(conn)
            ensure_durable_output_schema(conn)
        finally:
            conn.close()
        self.outcomes = OutcomeStore(self.database)
        self.positions = PositionStore(self.database)

    def pending_capture_jobs(self, *, at: datetime | None = None) -> tuple[dict[str, Any], ...]:
        at_text = utc_z(at or datetime.now(timezone.utc))
        conn = self.database.connect()
        try:
            rows = conn.execute(
                "SELECT j.* FROM project_a_analysis_jobs j JOIN project_a_analysis_job_status_history s "
                "ON s.status_id=(SELECT MAX(s2.status_id) FROM project_a_analysis_job_status_history s2 "
                "WHERE s2.job_id=j.job_id) WHERE s.status='PENDING_CAPTURE' "
                "AND (s.lease_expires_at IS NULL OR s.lease_expires_at<=?) "
                "AND NOT EXISTS (SELECT 1 FROM project_a_story_state_history h "
                "WHERE h.story_id=j.story_id AND h.status='CLOSED') "
                "ORDER BY j.requested_at,j.job_id", (at_text,)
            ).fetchall()
            return tuple(dict(row) for row in rows)
        finally:
            conn.close()

    def claim_capture_job(self, *, worker_id: str, at: datetime,
                          lease_seconds: int = 90) -> dict[str, Any] | None:
        if not 10 <= lease_seconds <= 300:
            raise ValueError("capture lease must be 10..300 seconds")
        at_text = utc_z(at)
        with self.database.transaction(immediate=True) as conn:
            expired = conn.execute(
                "SELECT j.job_id,s.worker_id FROM project_a_analysis_jobs j "
                "JOIN project_a_analysis_job_status_history s ON s.status_id=("
                "SELECT MAX(s2.status_id) FROM project_a_analysis_job_status_history s2 "
                "WHERE s2.job_id=j.job_id) WHERE s.status='CLAIMED' "
                "AND s.worker_id LIKE 'capture:%' AND s.lease_expires_at<=? "
                "ORDER BY j.requested_at,j.job_id LIMIT 1", (at_text,),
            ).fetchone()
            if expired is not None:
                retry_at = utc_z(at + timedelta(seconds=30))
                conn.execute(
                    "INSERT INTO project_a_analysis_job_status_history("
                    "job_id,status,recorded_at,worker_id,lease_expires_at,failure_code,detail) "
                    "VALUES (?,'PENDING_CAPTURE',?,?,?,?,?)",
                    (expired["job_id"], at_text, worker_id, retry_at,
                     "CAPTURE_LEASE_EXPIRED", "capture owner exited before completing its lease"),
                )
                _audit(conn, at=at_text, action="MCP_CAPTURE_LEASE_EXPIRED",
                       job_id=expired["job_id"], document={"retry_at": retry_at})
                return None
            row = conn.execute(
                "SELECT j.* FROM project_a_analysis_jobs j "
                "JOIN project_a_analysis_job_status_history s ON s.status_id=("
                "SELECT MAX(s2.status_id) FROM project_a_analysis_job_status_history s2 "
                "WHERE s2.job_id=j.job_id) WHERE s.status='PENDING_CAPTURE' "
                "AND (s.lease_expires_at IS NULL OR s.lease_expires_at<=?) "
                "AND NOT EXISTS (SELECT 1 FROM project_a_story_state_history h "
                "WHERE h.story_id=j.story_id AND h.status='CLOSED') "
                "ORDER BY j.requested_at,j.job_id LIMIT 1", (at_text,),
            ).fetchone()
            if row is None:
                return None
            lease_token = hashlib.sha256(os.urandom(32)).hexdigest()
            owner = f"capture:{worker_id}:{lease_token}"
            expiry = utc_z(at + timedelta(seconds=lease_seconds))
            conn.execute(
                "INSERT INTO project_a_analysis_job_status_history("
                "job_id,status,recorded_at,worker_id,lease_expires_at) "
                "VALUES (?,'CLAIMED',?,?,?)",
                (row["job_id"], at_text, owner, expiry),
            )
            _audit(conn, at=at_text, action="MCP_CAPTURE_CLAIMED", job_id=row["job_id"],
                   document={"lease_expires_at": expiry})
            result = dict(row)
            result["capture_lease_token"] = lease_token
            return result

    def recover_terminal_capture_job(self, job_id: str, *, at: datetime,
                                     actor: str,
                                     confirmation: str) -> dict[str, str]:
        """Append one explicit owner recovery transition for the sole approved job."""
        if job_id != ONE_SHOT_CAPTURE_RECOVERY_JOB_ID:
            raise PermissionError("capture recovery job is not owner-approved")
        if actor != "JONES" or confirmation != OWNER_CAPTURE_RECOVERY_CONFIRMATION:
            raise PermissionError("owner capture recovery confirmation is invalid")
        at_text = utc_z(at)
        detail = safe_failure_json(
            code="OWNER_AUTHORIZED_CAPTURE_RECOVERY",
            message="JONES authorized one pending capture transition for the named terminal job",
            error_type="OwnerAuthorizedRecovery",
        )
        with self.database.transaction(immediate=True) as conn:
            job = conn.execute(
                "SELECT job_id FROM project_a_analysis_jobs WHERE job_id=?", (job_id,)
            ).fetchone()
            if job is None:
                raise KeyError(job_id)
            used = conn.execute(
                "SELECT 1 FROM project_a_analysis_job_status_history "
                "WHERE job_id=? AND failure_code='OWNER_AUTHORIZED_CAPTURE_RECOVERY' LIMIT 1",
                (job_id,),
            ).fetchone()
            if used is not None:
                raise RuntimeError("owner capture recovery is single-use")
            prior = conn.execute(
                "SELECT status,failure_code FROM project_a_analysis_job_status_history "
                "WHERE job_id=? ORDER BY status_id DESC LIMIT 1", (job_id,)
            ).fetchone()
            if prior is None or prior["status"] != "TECHNICAL_FAILURE" \
                    or prior["failure_code"] != "CAPTURE_RETRY_EXHAUSTED":
                raise RuntimeError("capture job is not in the approved terminal state")
            conn.execute(
                "INSERT INTO project_a_analysis_job_status_history(" 
                "job_id,status,recorded_at,worker_id,failure_code,detail) "
                "VALUES (?,'PENDING_CAPTURE',?,?,?,?)",
                (job_id, at_text, "OWNER:JONES", "OWNER_AUTHORIZED_CAPTURE_RECOVERY", detail),
            )
            _audit(conn, at=at_text, action="OWNER_AUTHORIZED_CAPTURE_RECOVERY", job_id=job_id,
                   document={"actor": actor, "single_use": True})
        return {"job_id": job_id, "status": "PENDING_CAPTURE",
                "transition": "OWNER_AUTHORIZED_CAPTURE_RECOVERY"}

    def recover_terminal_capture_job_repeat(self, job_id: str, *, at: datetime,
                                             actor: str, confirmation: str) -> dict[str, str]:
        """Append the one additional recovery authorized by the closed-loop mission.

        It is deliberately separate from the original one-shot primitive: only
        the named natural Case job may use it, it remains explicit at the CLI,
        and the pre-existing owner transition remains immutable evidence.
        """
        if job_id != ONE_SHOT_CAPTURE_RECOVERY_JOB_ID:
            raise PermissionError("capture recovery job is not owner-approved")
        if actor != "JONES" or confirmation != OWNER_REPEAT_CAPTURE_RECOVERY_CONFIRMATION:
            raise PermissionError("repeat capture recovery confirmation is invalid")
        at_text = utc_z(at)
        code = "OWNER_AUTHORIZED_REPEAT_CAPTURE_RECOVERY"
        detail = safe_failure_json(
            code=code,
            message="JONES authorized one additional pending capture transition for the named terminal job",
            error_type="OwnerAuthorizedRecovery",
        )
        with self.database.transaction(immediate=True) as conn:
            job = conn.execute(
                "SELECT job_id FROM project_a_analysis_jobs WHERE job_id=?", (job_id,)
            ).fetchone()
            if job is None:
                raise KeyError(job_id)
            used = conn.execute(
                "SELECT 1 FROM project_a_analysis_job_status_history "
                "WHERE job_id=? AND failure_code=? LIMIT 1", (job_id, code),
            ).fetchone()
            if used is not None:
                raise RuntimeError("repeat owner capture recovery is single-use")
            prior = conn.execute(
                "SELECT status,failure_code FROM project_a_analysis_job_status_history "
                "WHERE job_id=? ORDER BY status_id DESC LIMIT 1", (job_id,)
            ).fetchone()
            if prior is None or prior["status"] != "TECHNICAL_FAILURE" \
                    or prior["failure_code"] != "CAPTURE_RETRY_EXHAUSTED":
                raise RuntimeError("capture job is not in the approved terminal state")
            conn.execute(
                "INSERT INTO project_a_analysis_job_status_history("
                "job_id,status,recorded_at,worker_id,failure_code,detail) "
                "VALUES (?,'PENDING_CAPTURE',?,?,?,?)",
                (job_id, at_text, "OWNER:JONES", code, detail),
            )
            _audit(conn, at=at_text, action=code, job_id=job_id,
                   document={"actor": actor, "single_use": True, "recovery_kind": "repeat"})
        return {"job_id": job_id, "status": "PENDING_CAPTURE", "transition": code}

    def recover_terminal_capture_job_final_diagnostic(self, job_id: str, *, at: datetime,
                                                       actor: str, confirmation: str) -> dict[str, str]:
        """Append the sole final diagnostic re-claim authorized by this mission."""
        if job_id != ONE_SHOT_CAPTURE_RECOVERY_JOB_ID:
            raise PermissionError("capture recovery job is not owner-approved")
        if actor != "JONES" or confirmation != OWNER_FINAL_CAPTURE_DIAGNOSTIC_CONFIRMATION:
            raise PermissionError("final capture diagnostic confirmation is invalid")
        at_text = utc_z(at)
        code = "OWNER_AUTHORIZED_FINAL_CAPTURE_DIAGNOSTIC"
        detail = safe_failure_json(
            code=code,
            message="JONES authorized one final diagnostic pending capture transition for the named terminal job",
            error_type="OwnerAuthorizedRecovery",
        )
        with self.database.transaction(immediate=True) as conn:
            job = conn.execute("SELECT job_id FROM project_a_analysis_jobs WHERE job_id=?", (job_id,)).fetchone()
            if job is None:
                raise KeyError(job_id)
            if conn.execute(
                "SELECT 1 FROM project_a_analysis_job_status_history WHERE job_id=? AND failure_code=? LIMIT 1",
                (job_id, code),
            ).fetchone() is not None:
                raise RuntimeError("final owner capture diagnostic is single-use")
            prior = conn.execute(
                "SELECT status,failure_code FROM project_a_analysis_job_status_history "
                "WHERE job_id=? ORDER BY status_id DESC LIMIT 1", (job_id,),
            ).fetchone()
            if prior is None or prior["status"] != "TECHNICAL_FAILURE" \
                    or prior["failure_code"] != "CAPTURE_RETRY_EXHAUSTED":
                raise RuntimeError("capture job is not in the approved terminal state")
            conn.execute(
                "INSERT INTO project_a_analysis_job_status_history("
                "job_id,status,recorded_at,worker_id,failure_code,detail) "
                "VALUES (?,'PENDING_CAPTURE',?,?,?,?)",
                (job_id, at_text, "OWNER:JONES", code, detail),
            )
            _audit(conn, at=at_text, action=code, job_id=job_id,
                   document={"actor": actor, "single_use": True, "recovery_kind": "final_diagnostic"})
        return {"job_id": job_id, "status": "PENDING_CAPTURE", "transition": code}

    def capture_failure(self, job_id: str, *, at: datetime, worker_id: str,
                        lease_token: str,
                        code: str, detail: str, maximum_attempts: int = 5) -> dict[str, str]:
        if not 1 <= maximum_attempts <= 10:
            raise ValueError("maximum capture attempts must be 1..10")
        at_text = utc_z(at)
        bounded_detail = safe_failure_json(code=code, message=detail)
        with self.database.transaction(immediate=True) as conn:
            latest = conn.execute(
                "SELECT status,worker_id,lease_expires_at FROM project_a_analysis_job_status_history WHERE job_id=? "
                "ORDER BY status_id DESC LIMIT 1", (job_id,),
            ).fetchone()
            if latest is None:
                raise KeyError(job_id)
            owner = f"capture:{worker_id}:{lease_token}"
            if (
                latest["status"] != "CLAIMED" or latest["worker_id"] != owner
                or latest["lease_expires_at"] < at_text
            ):
                raise RuntimeError("capture lease ownership mismatch or expired lease")
            attempts = int(conn.execute(
                "SELECT COUNT(*) FROM project_a_analysis_job_status_history "
                "WHERE job_id=? AND status='PENDING_CAPTURE' AND failure_code IS NOT NULL",
                (job_id,),
            ).fetchone()[0]) + 1
            if attempts >= maximum_attempts:
                failure_code = "CAPTURE_RETRY_EXHAUSTED"
                conn.execute(
                    "INSERT INTO project_a_analysis_job_status_history("
                    "job_id,status,recorded_at,worker_id,failure_code,detail) "
                    "VALUES (?,'TECHNICAL_FAILURE',?,?,?,?)",
                    (job_id, at_text, worker_id, failure_code, bounded_detail),
                )
                _audit(conn, at=at_text, action="MCP_CAPTURE_RETRY_EXHAUSTED", job_id=job_id,
                       document={"attempt": attempts, "failure_code": code})
                return {"status": "TECHNICAL_FAILURE", "failure_code": failure_code}
            delay_seconds = min(30 * (2 ** (attempts - 1)), 900)
            retry_at = utc_z(at + timedelta(seconds=delay_seconds))
            conn.execute(
                "INSERT INTO project_a_analysis_job_status_history("
                "job_id,status,recorded_at,worker_id,lease_expires_at,failure_code,detail) "
                "VALUES (?,'PENDING_CAPTURE',?,?,?,?,?)",
                (job_id, at_text, worker_id, retry_at, code, bounded_detail),
            )
            _audit(conn, at=at_text, action="MCP_CAPTURE_RETRY_SCHEDULED", job_id=job_id,
                   document={"attempt": attempts, "failure_code": code, "retry_at": retry_at})
            return {"status": "PENDING_CAPTURE", "failure_code": code}

    def record_capture(self, job_id: str, evidence: CapturedEvidence, *, at: datetime,
                       worker_id: str, lease_token: str) -> None:
        evidence.validate()
        at_text = utc_z(at)
        with self.database.transaction(immediate=True) as conn:
            job = conn.execute(
                "SELECT stage,capture_scope,canonical_event_id,request_context_json "
                "FROM project_a_analysis_jobs WHERE job_id=?",
                (job_id,)
            ).fetchone()
            if job is None:
                raise KeyError(job_id)
            bindings = {
                "job_id": job_id, "stage": job["stage"], "capture_scope": job["capture_scope"],
                "source_event_id": job["canonical_event_id"],
            }
            if any(evidence.manifest.get(key) != value for key, value in bindings.items()):
                raise ValueError("capture does not match its durable job binding")
            capture_request = json.loads(job["request_context_json"])["capture"]
            _validate_capture_results(evidence, capture_request, at)
            expected_capture_hash = _sha(capture_request)
            if evidence.manifest["capture_request_sha256"] != expected_capture_hash:
                raise ValueError("capture does not match the accepted MCP request")
            structured_json = canonical_json(evidence.structured_evidence)
            image_manifest = list(evidence.images)
            maximum_images = 5 if job["stage"] == "LIQ_BASELINE" else 2
            maximum_image_bytes = 20_000_000 if job["stage"] == "LIQ_BASELINE" else 8_000_000
            total_image_bytes = sum(Path(item["path"]).stat().st_size for item in evidence.images)
            if len(evidence.images) > maximum_images or total_image_bytes > maximum_image_bytes:
                raise ValueError("capture image evidence exceeds the stage budget")
            screenshot_requests = capture_request.get("accepted_request", {}).get(
                "screenshot_requests", []
            )
            minimum_images = sum(1 for item in screenshot_requests if item.get("required", True))
            if not minimum_images <= len(evidence.images) <= len(screenshot_requests):
                raise ValueError("capture screenshot count does not match the accepted request")
            if len(structured_json.encode("utf-8")) > 262_144:
                raise ValueError("structured evidence exceeds 262144 bytes")
            latest = conn.execute(
                "SELECT status,worker_id,lease_expires_at FROM project_a_analysis_job_status_history WHERE job_id=? "
                "ORDER BY status_id DESC LIMIT 1", (job_id,),
            ).fetchone()
            if latest is None:
                raise KeyError(job_id)
            owner = f"capture:{worker_id}:{lease_token}"
            if (
                latest["status"] != "CLAIMED" or latest["worker_id"] != owner
                or latest["lease_expires_at"] < at_text
            ):
                raise RuntimeError("capture lease ownership mismatch or expired lease")
            manifest_json = canonical_json(evidence.manifest)
            manifest_sha = _sha({
                "manifest": evidence.manifest,
                "structured_evidence_sha256": hashlib.sha256(
                    structured_json.encode("utf-8")
                ).hexdigest(),
                "images": [
                    {key: item[key] for key in ("evidence_id", "media_type", "sha256")}
                    for item in image_manifest
                ],
            })
            capture_id = _digest("capture_", job_id, manifest_sha)
            conn.execute(
                "INSERT INTO project_a_analysis_captures(capture_id,job_id,completed_at,manifest_json,"
                "manifest_sha256,structured_evidence_json,image_manifest_json,capture_complete) "
                "VALUES (?,?,?,?,?,?,?,1)",
                (capture_id, job_id, at_text, manifest_json, manifest_sha,
                 structured_json, canonical_json(image_manifest)),
            )
            if job["stage"] == "LIQ_BASELINE":
                case = conn.execute(
                    "SELECT m.case_id FROM project_a_case_story_map m JOIN project_a_analysis_jobs j "
                    "ON j.story_id=m.story_id WHERE j.job_id=?", (job_id,)
                ).fetchone()
                if case is not None:
                    bound = conn.execute(
                        "SELECT capture_manifest_sha256 FROM project_a_case_baseline_captures WHERE case_id=?",
                        (case["case_id"],),
                    ).fetchone()
                    if bound is not None and bound["capture_manifest_sha256"] != manifest_sha:
                        raise RuntimeError("immutable Case baseline capture conflicts")
                    if bound is None:
                        conn.execute(
                            "INSERT INTO project_a_case_baseline_captures(case_id,capture_manifest_sha256,captured_at) "
                            "VALUES (?,?,?)", (case["case_id"], manifest_sha, at_text),
                        )
            conn.execute(
                "INSERT INTO project_a_analysis_job_status_history(job_id,status,recorded_at) "
                "VALUES (?,'CAPTURED',?)", (job_id, at_text),
            )
            _audit(conn, at=at_text, action="MCP_CAPTURE_COMPLETED", job_id=job_id,
                   document={"capture_id": capture_id, "manifest_sha256": manifest_sha,
                             "image_count": len(evidence.images)})

    def claim_next(self, *, worker_id: str, at: datetime, lease_seconds: int = 180,
                   job_id: str | None = None) -> dict | None:
        at_text = utc_z(at)
        expiry = utc_z(at + timedelta(seconds=lease_seconds))
        with self.database.transaction(immediate=True) as conn:
            parameters = (at_text, job_id) if job_id else (at_text,)
            row = conn.execute(
                "SELECT j.*,s.status,s.lease_expires_at FROM project_a_analysis_jobs j "
                "JOIN project_a_analysis_job_status_history s ON s.status_id=(SELECT MAX(s2.status_id) "
                "FROM project_a_analysis_job_status_history s2 WHERE s2.job_id=j.job_id) "
                "WHERE (s.status='CAPTURED' OR (s.status='CLAIMED' AND s.lease_expires_at<?)) "
                "AND (s.status!='CLAIMED' OR s.worker_id NOT LIKE 'capture:%') "
                + ("AND j.job_id=? " if job_id else "") +
                "AND NOT EXISTS (SELECT 1 FROM project_a_story_state_history h "
                "WHERE h.story_id=j.story_id AND h.status='CLOSED') "
                "AND NOT EXISTS (SELECT 1 FROM project_a_analysis_jobs prior "
                "JOIN project_a_analysis_job_status_history ps ON ps.status_id=(SELECT MAX(ps2.status_id) "
                "FROM project_a_analysis_job_status_history ps2 WHERE ps2.job_id=prior.job_id) "
                "WHERE prior.story_id=j.story_id AND (prior.e1_count < j.e1_count "
                "OR (prior.e1_count=j.e1_count AND prior.requested_at<j.requested_at)) "
                "AND ps.status!='COMPLETED') "
                "ORDER BY j.requested_at,j.job_id LIMIT 1", parameters,
            ).fetchone()
            if row is None:
                return None
            conn.execute(
                "INSERT INTO project_a_analysis_job_status_history(job_id,status,recorded_at,worker_id,lease_expires_at) "
                "VALUES (?,'CLAIMED',?,?,?)", (row["job_id"], at_text, worker_id, expiry),
            )
            _audit(conn, at=at_text, action="JOB_CLAIMED", story_id=row["story_id"],
                   job_id=row["job_id"], document={"worker_id": worker_id, "lease_expires_at": expiry})
            return dict(row)

    def load_job_bundle(self, job_id: str) -> tuple[dict, CapturedEvidence]:
        conn = self.database.connect()
        try:
            job = conn.execute("SELECT * FROM project_a_analysis_jobs WHERE job_id=?", (job_id,)).fetchone()
            capture = conn.execute("SELECT * FROM project_a_analysis_captures WHERE job_id=?", (job_id,)).fetchone()
            if job is None or capture is None or capture["capture_complete"] != 1:
                raise RuntimeError("complete capture is required")
            evidence = CapturedEvidence(
                manifest=json.loads(capture["manifest_json"]),
                structured_evidence=json.loads(capture["structured_evidence_json"]),
                images=tuple(json.loads(capture["image_manifest_json"])),
            )
            evidence.validate()
            document = dict(job)
            document["request_context"] = json.loads(job["request_context_json"])
            if job["stage"] == "E1_DELTA":
                document["request_context"]["story_memory"] = _bounded_story_context(
                    conn, job["story_id"]
                )
            document["capture_manifest_sha256"] = capture["manifest_sha256"]
            return document, evidence
        finally:
            conn.close()

    def begin_provider_attempt(self, job: dict, *, model: str, request_manifest_sha256: str,
                               client_request_id: str, at: datetime,
                               idempotency_key: str | None = None) -> str:
        idempotency_key = idempotency_key or ("project-a-" + job["analysis_id"])
        at_text = utc_z(at)
        with self.database.transaction(immediate=True) as conn:
            existing = conn.execute(
                "SELECT * FROM project_a_provider_attempts WHERE job_id=? "
                "AND idempotency_key=? AND outcome='REQUESTED'", (job["job_id"], idempotency_key),
            ).fetchone()
            if existing:
                if (
                    existing["model"] != model
                    or existing["request_manifest_sha256"] != request_manifest_sha256
                    or existing["client_request_id"] != client_request_id
                ):
                    raise RuntimeError("provider retry identity conflicts with durable attempt")
                return existing["attempt_id"]
            attempt_id = _digest("provider_attempt_", job["job_id"], idempotency_key)
            conn.execute(
                "INSERT INTO project_a_provider_attempts(attempt_id,job_id,idempotency_key,client_request_id,"
                "model,started_at,outcome,request_manifest_sha256) VALUES (?,?,?,?,?,?,'REQUESTED',?)",
                (attempt_id, job["job_id"], idempotency_key, client_request_id, model, at_text,
                 request_manifest_sha256),
            )
            _audit(conn, at=at_text, action="PROVIDER_REQUEST_DURABLY_STARTED",
                   story_id=job["story_id"], job_id=job["job_id"],
                   document={"attempt_id": attempt_id, "client_request_id": client_request_id,
                             "idempotency_key": idempotency_key, "model": model,
                             "request_manifest_sha256": request_manifest_sha256})
            return attempt_id

    def routing_candidate(self, job_id: str, attempt_number: int) -> dict | None:
        if attempt_number not in (1, 2):
            raise ValueError("invalid bounded routing attempt")
        conn = self.database.connect()
        try:
            row = conn.execute(
                "SELECT * FROM project_a_analysis_routing_ledger "
                "WHERE job_id=? AND attempt_number=?",
                (job_id, attempt_number),
            ).fetchone()
            if row is None:
                return None
            value = dict(row)
            value["grade"] = json.loads(value.pop("candidate_grade_json"))
            return value
        finally:
            conn.close()
    def record_routing_candidate(self, *, job: dict, attempt_number: int, role: str,
                                 route: str, model: str, reasoning_effort: str,
                                 request_manifest_sha256: str, client_request_id: str,
                                 idempotency_key: str, response, at: datetime,
                                 review_reason: str | None = None) -> None:
        """Persist every returned candidate before any bounded handoff decision."""
        if attempt_number not in (1, 2) or role not in {"PRIMARY", "SOL_REVIEW"}:
            raise ValueError("invalid bounded routing attempt")
        if (
            attempt_number == 1
            and (role != "PRIMARY" or route not in {"SOL", "TERRA"} or review_reason is not None)
        ):
            raise ValueError("primary routing candidate identity is invalid")
        if (
            attempt_number == 2
            and (
                role != "SOL_REVIEW" or route != "SOL_REVIEW"
                or review_reason not in {
                    "DIRECTION_REVERSAL", "EVIDENCE_CONFLICT_OR_INVALID",
                }
            )
        ):
            raise ValueError("Sol review routing candidate identity is invalid")
        if reasoning_effort != "medium":
            raise ValueError("Project A routing effort must be medium")
        validate_contract(PROJECT_A_GRADE_SCHEMA_V2, response.grade)
        validate_analysis_result(response.grade)
        expected_identity = {
            "story_id": job["story_id"], "analysis_id": job["analysis_id"],
            "parent_analysis_id": job["parent_analysis_id"], "stage": job["stage"],
            "e1_count": job["e1_count"],
        }
        if any(response.grade.get(key) != value for key, value in expected_identity.items()):
            raise RuntimeError("routing candidate identity does not match the durable job")
        confidence = response.grade["confidence"]
        expected_band = (
            "LOW" if confidence < 0.4 else "MEDIUM" if confidence < 0.6
            else "HIGH" if confidence < 0.8 else "VERY_HIGH"
        )
        if response.grade["probability_band"] != expected_band:
            raise RuntimeError("routing candidate probability band is inconsistent")
        grade_json = canonical_json(response.grade)
        with self.database.transaction(immediate=True) as conn:
            routing_id = _digest("routing_", job["job_id"], str(attempt_number))
            existing = conn.execute("SELECT * FROM project_a_analysis_routing_ledger WHERE job_id=? AND attempt_number=?", (job["job_id"], attempt_number)).fetchone()
            if existing is not None:
                if (
                    existing["request_manifest_sha256"] != request_manifest_sha256
                    or existing["client_request_id"] != client_request_id
                    or existing["model"] != model
                    or existing["response_id"] != response.response_id
                ):
                    raise RuntimeError("routing retry identity conflicts with durable attempt")
                return
            requested = conn.execute(
                "SELECT * FROM project_a_provider_attempts WHERE job_id=? "
                "AND idempotency_key=? AND outcome='REQUESTED'",
                (job["job_id"], idempotency_key),
            ).fetchone()
            if (
                requested is None
                or requested["model"] != model
                or requested["request_manifest_sha256"] != request_manifest_sha256
                or requested["client_request_id"] != client_request_id
            ):
                raise RuntimeError("routing candidate has no matching durable request")
            conn.execute(
                "INSERT INTO project_a_analysis_routing_ledger(routing_id,job_id,attempt_number,role,route,model,reasoning_effort,request_manifest_sha256,client_request_id,candidate_grade_json,candidate_grade_sha256,raw_response_sha256,response_id,provider_request_id,review_reason,recorded_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (routing_id, job["job_id"], attempt_number, role, route, model, reasoning_effort,
                 request_manifest_sha256, client_request_id, grade_json,
                 hashlib.sha256(grade_json.encode()).hexdigest(), response.raw_response_sha256,
                 response.response_id, response.provider_request_id, review_reason, utc_z(at)),
            )
            validated_id = _digest(
                "provider_validated_", requested["attempt_id"], response.response_id
            )
            conn.execute(
                "INSERT INTO project_a_provider_attempts(attempt_id,job_id,idempotency_key,"
                "client_request_id,provider_response_id,provider_request_id,model,started_at,"
                "ended_at,outcome,request_manifest_sha256,raw_response_sha256) "
                "VALUES (?,?,?,?,?,?,?,?,?,'VALIDATED',?,?)",
                (
                    validated_id, job["job_id"], idempotency_key, client_request_id,
                    response.response_id, response.provider_request_id, model,
                    requested["started_at"], utc_z(at), request_manifest_sha256,
                    response.raw_response_sha256,
                ),
            )
            _audit(conn, at=utc_z(at), action="ROUTING_CANDIDATE_RECORDED", story_id=job["story_id"], job_id=job["job_id"], document={"attempt_number": attempt_number, "role": role, "route": route, "model": model, "reasoning_effort": reasoning_effort, "request_manifest_sha256": request_manifest_sha256, "review_reason": review_reason})

    def complete(self, *, job: dict, grade: dict, model: str, client_request_id: str,
                 response_id: str, provider_request_id: str | None, raw_response_sha256: str,
                 request_manifest_sha256: str, at: datetime,
                 idempotency_key: str | None = None) -> None:
        at_text = utc_z(at)
        validate_contract(PROJECT_A_GRADE_SCHEMA_V2, grade)
        validate_analysis_result(grade)
        expected_identity = {
            "story_id": job["story_id"], "analysis_id": job["analysis_id"],
            "parent_analysis_id": job["parent_analysis_id"], "stage": job["stage"],
            "e1_count": job["e1_count"],
        }
        if any(grade.get(key) != value for key, value in expected_identity.items()):
            raise RuntimeError("validated Grade identity changed before persistence")
        confidence = grade["confidence"]
        expected_band = (
            "LOW" if confidence < 0.4 else "MEDIUM" if confidence < 0.6
            else "HIGH" if confidence < 0.8 else "VERY_HIGH"
        )
        if grade["probability_band"] != expected_band:
            raise RuntimeError("Grade probability band changed before persistence")
        recorded_trajectory = (job.get("request_context") or {}).get("trajectory") or {}
        merged_trajectory = dict(grade["trajectory"])
        for field in TRAJECTORY_FIELDS:
            recorded = recorded_trajectory.get(field)
            supplied = merged_trajectory.get(field)
            if recorded is not None and supplied not in (None, recorded):
                raise RuntimeError("provider cannot replace trusted trajectory timestamps")
            if recorded is not None:
                merged_trajectory[field] = recorded
        grade = {**grade, "trajectory": merged_trajectory}
        grade = with_result_availability(grade, persisted_at=at_text)
        grade_json = canonical_json(grade)
        with self.database.transaction(immediate=True) as conn:
            if conn.execute("SELECT 1 FROM project_a_analysis_results WHERE analysis_id=?",
                            (job["analysis_id"],)).fetchone():
                return
            if idempotency_key is None:
                attempt = conn.execute(
                    "SELECT * FROM project_a_provider_attempts WHERE job_id=? "
                    "AND outcome='REQUESTED' ORDER BY started_at DESC,attempt_id DESC LIMIT 1",
                    (job["job_id"],),
                ).fetchone()
            else:
                attempt = conn.execute(
                    "SELECT * FROM project_a_provider_attempts WHERE job_id=? "
                    "AND idempotency_key=? AND outcome='REQUESTED'",
                    (job["job_id"], idempotency_key),
                ).fetchone()
            if attempt is None:
                raise RuntimeError("durable provider attempt is missing")
            if (
                attempt["model"] != model
                or attempt["client_request_id"] != client_request_id
                or attempt["request_manifest_sha256"] != request_manifest_sha256
            ):
                raise RuntimeError("final provider response does not match durable request")
            validated_attempt = _digest("provider_validated_", attempt["attempt_id"], response_id)
            existing_validated = conn.execute(
                "SELECT * FROM project_a_provider_attempts WHERE job_id=? "
                "AND idempotency_key=? AND outcome='VALIDATED'",
                (job["job_id"], attempt["idempotency_key"]),
            ).fetchone()
            if existing_validated is None:
                conn.execute(
                    "INSERT INTO project_a_provider_attempts(attempt_id,job_id,idempotency_key,client_request_id,"
                    "provider_response_id,provider_request_id,model,started_at,ended_at,outcome,"
                    "request_manifest_sha256,raw_response_sha256) VALUES (?,?,?,?,?,?,?,?,?,'VALIDATED',?,?)",
                    (validated_attempt, job["job_id"], attempt["idempotency_key"], client_request_id,
                     response_id, provider_request_id, model, attempt["started_at"], at_text,
                     request_manifest_sha256, raw_response_sha256),
                )
            elif (
                existing_validated["provider_response_id"] != response_id
                or existing_validated["raw_response_sha256"] != raw_response_sha256
            ):
                raise RuntimeError("validated provider response identity conflict")
            conn.execute(
                "INSERT INTO project_a_analysis_results(analysis_id,story_id,job_id,parent_analysis_id,"
                "completed_at,grade_json,grade_sha256,evidence_manifest_sha256,client_request_id,"
                "provider_response_id,provider_request_id,model) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (job["analysis_id"], job["story_id"], job["job_id"], job["parent_analysis_id"],
                 at_text, grade_json, hashlib.sha256(grade_json.encode("utf-8")).hexdigest(),
                 job["capture_manifest_sha256"], client_request_id, response_id,
                 provider_request_id, model),
            )
            # Missing 1m numeric evidence blocks IN but never rewrites the canonical
            # Opportunity Grade. Grade and Entry Decision are separate concepts.
            job_context = json.loads(conn.execute(
                "SELECT request_context_json FROM project_a_analysis_jobs WHERE job_id=?",
                (job["job_id"],)).fetchone()["request_context_json"])
            present_read_ids = {
                item.get("request_id")
                for item in job_context.get("capture", {}).get("accepted_request", {}).get("structured_reads", [])
            }
            capabilities = evidence_capabilities(present_read_ids)
            gate = degraded_evidence_gate(grade, capabilities)
            effective_grade = {**grade, "grade": gate["effective_grade"],
                               "entry_decision": gate["effective_entry_decision"]}
            effective_grade_json = canonical_json(effective_grade)
            capture = conn.execute(
                "SELECT completed_at,manifest_sha256,structured_evidence_json "
                "FROM project_a_analysis_captures "
                "WHERE job_id=?", (job["job_id"],)
            ).fetchone()
            closed = conn.execute(
                "SELECT 1 FROM project_a_story_state_history "
                "WHERE story_id=? AND status='CLOSED' LIMIT 1",
                (job["story_id"],),
            ).fetchone() is not None
            # Candidate creation is deliberately before output enqueueing and within
            # this transaction: each material executable E1 remains independent.
            candidate_summary = (
                None
                if closed
                else create_candidate(
                    conn, job=job, grade=grade, effective_grade=effective_grade,
                    capture=dict(capture) if capture else None, at=at_text,
                )
            )
            previous = conn.execute(
                "SELECT * FROM project_a_story_state_history WHERE story_id=? "
                "ORDER BY state_id DESC LIMIT 1", (job["story_id"],),
            ).fetchone()
            if previous and previous["status"] == "ACTIVE" and previous["e1_count"] > job["e1_count"]:
                raise RuntimeError("story state monotonicity violation")
            big_picture = (
                {
                    "symbol": "XAUUSD", "feed": "ICMARKETS",
                    "established_by": job["analysis_id"],
                    "expected_direction": grade["expected_direction"],
                    "inherited_thesis": grade["inherited_thesis"],
                    "invalidation": grade["invalidation"],
                }
                if job["stage"] == "LIQ_BASELINE" else
                json.loads(previous["big_picture_json"]) if previous else
                {"symbol": "XAUUSD", "feed": "ICMARKETS"}
            )
            baseline = (
                job["analysis_id"] if job["stage"] == "LIQ_BASELINE" else
                previous["liquidity_baseline_analysis_id"] if previous else None
            )
            if not closed:
                conn.execute(
                    "INSERT INTO project_a_story_state_history(story_id,analysis_id,status,e1_count,"
                    "big_picture_json,liquidity_baseline_analysis_id,latest_analysis_id,latest_grade_json,"
                    "decision,recorded_at,actor) VALUES (?,?,'ACTIVE',?,?,?,?,?,NULL,?,'PROJECT_A_ANALYSIS_WORKER')",
                    (job["story_id"], job["analysis_id"], job["e1_count"], canonical_json(big_picture),
                     baseline, job["analysis_id"], effective_grade_json, at_text),
                )
                case = conn.execute(
                    "SELECT c.case_id FROM project_a_cases c JOIN project_a_case_story_map m "
                    "ON m.case_id=c.case_id WHERE m.story_id=?", (job["story_id"],)
                ).fetchone()
                if case is None:
                    raise RuntimeError("materialised result has no durable Case mapping")
                enqueue_result(
                    conn, case_id=case["case_id"], story_id=job["story_id"],
                    analysis_id=job["analysis_id"], grade=effective_grade, at=at_text,
                )
            conn.execute(
                "INSERT INTO project_a_analysis_job_status_history(job_id,status,recorded_at,worker_id) "
                "VALUES (?,'COMPLETED',?,?)", (job["job_id"], at_text, "PROJECT_A_ANALYSIS_WORKER"),
            )
            _audit(conn, at=at_text, action=(
                       "VALIDATED_GRADE_IGNORED_AFTER_CLOSURE" if closed
                       else "VALIDATED_GRADE_MATERIALISED"),
                   story_id=job["story_id"], job_id=job["job_id"],
                   document={"analysis_id": job["analysis_id"], "stage": job["stage"],
                             "e1_count": job["e1_count"], "response_id": response_id,
                             "provider_request_id": provider_request_id, "model": model,
                             "raw_grade": grade["grade"], "raw_entry_decision": grade["entry_decision"],
                             "effective_grade": gate["effective_grade"],
                             "entry_decision": gate["effective_entry_decision"],
                             "evidence_status": gate["evidence_status"],
                             "degraded_evidence": gate["evidence_status"] == "DEGRADED_EVIDENCE",
                             "missing_capabilities": gate["missing_capabilities"],
                             "capability_cap_reason": gate["cap_reason"],
                             "supporting_evidence_debt": gate["supporting_evidence_debt"],
                             "hypothetical_candidate": candidate_summary})

    def technical_failure(self, job: dict, *, code: str, detail: str, at: datetime,
                          model: str | None = None) -> None:
        at_text = utc_z(at)
        with self.database.transaction(immediate=True) as conn:
            conn.execute(
                "INSERT INTO project_a_analysis_job_status_history(job_id,status,recorded_at,worker_id,"
                "failure_code,detail) VALUES (?,'TECHNICAL_FAILURE',?,'PROJECT_A_ANALYSIS_WORKER',?,?)",
                (job["job_id"], at_text, code, detail[:240]),
            )
            attempt = conn.execute(
                "SELECT * FROM project_a_provider_attempts WHERE job_id=? AND outcome='REQUESTED' "
                "ORDER BY started_at DESC LIMIT 1", (job["job_id"],),
            ).fetchone()
            if attempt is not None:
                failed_id = _digest("provider_failed_", attempt["attempt_id"], code)
                conn.execute(
                    "INSERT OR IGNORE INTO project_a_provider_attempts(attempt_id,job_id,idempotency_key,"
                    "client_request_id,model,started_at,ended_at,outcome,failure_code,request_manifest_sha256) "
                    "VALUES (?,?,?,?,?,?,?,'TECHNICAL_FAILURE',?,?)",
                    (failed_id, job["job_id"], attempt["idempotency_key"], attempt["client_request_id"],
                     model or attempt["model"], attempt["started_at"], at_text, code,
                     attempt["request_manifest_sha256"]),
                )
            _audit(conn, at=at_text, action="TECHNICAL_FAILURE", story_id=job["story_id"],
                   job_id=job["job_id"], document={"code": code, "detail": detail[:240]})

    def close_story(self, story_id: str, *, decision: str, at: datetime, actor: str = "JONES") -> None:
        if decision not in {"ENTERED", "SKIPPED"} or actor != "JONES":
            raise ValueError("only Jones ENTERED or SKIPPED may close a story")
        at_text = utc_z(at)
        with self.database.transaction(immediate=True) as conn:
            story = conn.execute("SELECT * FROM project_a_analysis_stories WHERE story_id=?", (story_id,)).fetchone()
            if story is None:
                raise KeyError(story_id)
            previous = conn.execute(
                "SELECT * FROM project_a_story_state_history WHERE story_id=? ORDER BY state_id DESC LIMIT 1",
                (story_id,),
            ).fetchone()
            if previous and previous["status"] == "CLOSED":
                if previous["decision"] == decision:
                    return
                raise RuntimeError("story is already closed with another Jones decision")
            conn.execute(
                "INSERT INTO project_a_story_state_history(story_id,analysis_id,status,e1_count,"
                "big_picture_json,liquidity_baseline_analysis_id,latest_analysis_id,latest_grade_json,"
                "decision,recorded_at,actor) VALUES (?,NULL,'CLOSED',?,?,?,?,?,?,?,'JONES')",
                (story_id, previous["e1_count"] if previous else 0,
                 previous["big_picture_json"] if previous else canonical_json({"symbol": "XAUUSD"}),
                 previous["liquidity_baseline_analysis_id"] if previous else None,
                 previous["latest_analysis_id"] if previous else None,
                 previous["latest_grade_json"] if previous else None, decision, at_text),
            )
            case = conn.execute(
                "SELECT c.* FROM project_a_cases c JOIN project_a_case_story_map m ON m.case_id=c.case_id "
                "WHERE m.story_id=?", (story_id,)
            ).fetchone()
            if case is None:
                raise RuntimeError("Story has no durable Case mapping")
            if case["status"] != "CLOSED":
                version = int(case["case_version"]) + 1
                conn.execute("UPDATE project_a_cases SET status='CLOSED',case_version=? WHERE case_id=?",
                             (version, case["case_id"]))
                _case_state(conn, case_id=case["case_id"], version=version, status="CLOSED",
                            code=f"JONES_{decision}", at=at_text, detail={"story_id": story_id})
                _case_audit(conn, case_id=case["case_id"], at=at_text, action="CASE_CLOSED_BY_JONES",
                            document={"decision": decision, "story_id": story_id})
            _audit(conn, at=at_text, action="STORY_CLOSED_BY_JONES", story_id=story_id,
                   document={"decision": decision, "actor": "JONES"})
            latest_grade = json.loads(previous["latest_grade_json"]) if previous and previous["latest_grade_json"] else None
            enqueue_jones_decision(conn, case_id=case["case_id"], story_id=story_id,
                                   decision=decision, grade=latest_grade, at=at_text)

    def heartbeat(self, *, worker_id: str, provider_enabled: bool, at: datetime,
                  error_code: str | None = None, loaded_revision: str = "UNKNOWN",
                  process_started_at: str = "UNKNOWN") -> None:
        if not loaded_revision or len(loaded_revision) > 64:
            raise ValueError("loaded runtime revision is invalid")
        if not process_started_at or len(process_started_at) > 40:
            raise ValueError("runtime process start timestamp is invalid")
        with self.database.transaction(immediate=True) as conn:
            conn.execute(
                "INSERT INTO project_a_analysis_worker_health(worker_id,pid,provider_enabled,last_heartbeat_at,last_error_code) "
                "VALUES (?,?,?,?,?) ON CONFLICT(worker_id) DO UPDATE SET pid=excluded.pid,"
                "provider_enabled=excluded.provider_enabled,last_heartbeat_at=excluded.last_heartbeat_at,"
                "last_error_code=excluded.last_error_code",
                (worker_id, os.getpid(), int(provider_enabled), utc_z(at), error_code),
            )
            conn.execute(
                "INSERT INTO project_a_analysis_worker_runtime(worker_id,loaded_revision,process_started_at,reported_at) "
                "VALUES (?,?,?,?) ON CONFLICT(worker_id) DO UPDATE SET "
                "loaded_revision=excluded.loaded_revision,process_started_at=excluded.process_started_at,"
                "reported_at=excluded.reported_at",
                (worker_id, loaded_revision, process_started_at, utc_z(at)),
            )

    def inspect_jobs(self, status: str | None = None) -> list[dict]:
        conn = self.database.connect()
        try:
            rows = conn.execute(
                "SELECT j.*,s.status,s.recorded_at AS status_recorded_at,s.failure_code,s.detail "
                "FROM project_a_analysis_jobs j JOIN project_a_analysis_job_status_history s "
                "ON s.status_id=(SELECT MAX(s2.status_id) FROM project_a_analysis_job_status_history s2 "
                "WHERE s2.job_id=j.job_id) " + ("WHERE s.status=? " if status else "") +
                "ORDER BY j.requested_at,j.job_id", ((status,) if status else ()),
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def active_cases(self, *, at: datetime) -> list[dict]:
        conn = self.database.connect()
        try:
            rows = conn.execute(
                "SELECT c.*,m.story_id,ss.successor_case_id AS superseded_by_case_id,"
                "ss.superseded_at,CASE WHEN c.status='CLOSED' THEN 'CLOSED' "
                "WHEN ss.prior_case_id IS NOT NULL THEN 'SUPERSEDED' ELSE c.status END AS effective_status "
                "FROM project_a_cases c JOIN project_a_case_story_map m ON m.case_id=c.case_id "
                "LEFT JOIN project_a_case_supersessions ss ON ss.prior_case_id=c.case_id "
                "WHERE c.status!='CLOSED' AND ss.prior_case_id IS NULL ORDER BY c.opened_at,c.case_id",
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def case_by_id(self, case_id: str) -> dict | None:
        conn = self.database.connect()
        try:
            row = conn.execute(
                "SELECT c.*,m.story_id,ss.successor_case_id AS superseded_by_case_id,ss.superseded_at,"
                "CASE WHEN c.status='CLOSED' THEN 'CLOSED' WHEN ss.prior_case_id IS NOT NULL "
                "THEN 'SUPERSEDED' ELSE c.status END AS effective_status "
                "FROM project_a_cases c JOIN project_a_case_story_map m ON m.case_id=c.case_id "
                "LEFT JOIN project_a_case_supersessions ss ON ss.prior_case_id=c.case_id "
                "WHERE c.case_id=?", (case_id,),
            ).fetchone()
            return None if row is None else dict(row)
        finally:
            conn.close()

    def cases_by_level(self, level_id: str, level_version: str) -> list[dict]:
        conn = self.database.connect()
        try:
            return [dict(row) for row in conn.execute(
                "SELECT c.*,m.story_id,ss.successor_case_id AS superseded_by_case_id,ss.superseded_at,"
                "CASE WHEN c.status='CLOSED' THEN 'CLOSED' WHEN ss.prior_case_id IS NOT NULL "
                "THEN 'SUPERSEDED' ELSE c.status END AS effective_status "
                "FROM project_a_cases c JOIN project_a_case_story_map m ON m.case_id=c.case_id "
                "LEFT JOIN project_a_case_supersessions ss ON ss.prior_case_id=c.case_id "
                "WHERE c.level_id=? AND c.level_version=? ORDER BY c.generation",
                (level_id, level_version),
            ).fetchall()]
        finally:
            conn.close()

    def case_event_history(self, case_id: str) -> list[dict]:
        conn = self.database.connect()
        try:
            return [dict(row) for row in conn.execute(
                "SELECT * FROM project_a_case_event_history WHERE case_id=? ORDER BY event_history_id", (case_id,)
            ).fetchall()]
        finally:
            conn.close()

    def case_state(self, case_id: str) -> dict | None:
        return self.case_by_id(case_id)

    def renko_observation(self, canonical_event_id: str) -> dict | None:
        conn = self.database.connect()
        try:
            row = conn.execute(
                "SELECT o.*,s.status AS disposition,s.recorded_at AS disposition_recorded_at,s.detail_json "
                "FROM project_a_renko_observations o JOIN project_a_renko_observation_state_history s "
                "ON s.state_id=(SELECT MAX(s2.state_id) FROM project_a_renko_observation_state_history s2 "
                "WHERE s2.observation_id=o.observation_id) WHERE o.canonical_event_id=?", (canonical_event_id,)
            ).fetchone()
            return None if row is None else dict(row)
        finally:
            conn.close()

    def case_renko_projections(self, case_id: str) -> list[dict]:
        conn = self.database.connect()
        try:
            return [dict(row) for row in conn.execute(
                "SELECT * FROM project_a_case_renko_projections WHERE case_id=? ORDER BY e1_count,projected_at,projection_id",
                (case_id,),
            ).fetchall()]
        finally:
            conn.close()

    def recover_renko_quarantine(self, *, at: datetime, limit: int | None = None) -> dict[str, int]:
        with self.database.transaction(immediate=True) as conn:
            return recover_renko_quarantine(conn, at=at, limit=limit)

    def sweep_quarantine(self, *, worker_id: str, at: datetime,
                         limit: int = QUARANTINE_SWEEP_LIMIT_PER_TICK) -> dict[str, Any]:
        """Self-driving, bounded, restart-safe reorder sweep for the worker loop.

        Records durable sweep health on both success and failure. A sweep failure
        is captured and reported, never raised, so a transient sweep problem does
        not permanently stop unrelated later capture/provider work.
        """
        at_text = utc_z(at)
        try:
            with self.database.transaction(immediate=True) as conn:
                counts = recover_renko_quarantine(conn, at=at, limit=limit)
                stats = _quarantine_pending_stats(conn, at=at)
                _record_sweep_health(conn, worker_id=worker_id, at=at_text, counts=counts, success=True)
            return {"ok": True, **counts, **stats}
        except (sqlite3.Error, RuntimeError, ValueError, KeyError, TypeError, OSError) as exc:
            with self.database.transaction(immediate=True) as conn:
                _record_sweep_health(conn, worker_id=worker_id, at=at_text,
                                     counts={"projected": 0, "orphaned": 0, "scanned": 0},
                                     success=False, failure_code=type(exc).__name__)
            return {"ok": False, "failure_code": type(exc).__name__, "detail": str(exc)[:240]}

    def quarantine_counters(self, *, at: datetime) -> dict[str, Any]:
        conn = self.database.connect()
        try:
            stats = _quarantine_pending_stats(conn, at=at)
            dispositions = {
                row["status"]: row["count"] for row in conn.execute(
                    "SELECT s.status,COUNT(*) AS count FROM project_a_renko_observations o "
                    "JOIN project_a_renko_observation_state_history s "
                    "ON s.state_id=(SELECT MAX(s2.state_id) FROM project_a_renko_observation_state_history s2 "
                    "WHERE s2.observation_id=o.observation_id) GROUP BY s.status"
                ).fetchall()
            }
            sweeps = [dict(row) for row in conn.execute(
                "SELECT * FROM project_a_quarantine_sweep_health ORDER BY worker_id"
            ).fetchall()]
            return {
                "pending_reorder": stats["pending_reorder"],
                "oldest_pending_age_seconds": stats["oldest_pending_age_seconds"],
                "projected": int(dispositions.get("PROJECTED", 0)),
                "orphaned": int(dispositions.get("ORPHAN_NO_PRIOR_LIQ", 0)),
                "rejected": int(dispositions.get("REJECTED", 0)),
                "last_successful_sweep_at": max((s["last_success_at"] for s in sweeps if s["last_success_at"]),
                                                default=None),
                "last_sweep_failure_at": max((s["last_failure_at"] for s in sweeps if s["last_failure_at"]),
                                             default=None),
                "sweep_workers": sweeps,
            }
        finally:
            conn.close()

    def quarantine_observations(self, *, at: datetime, limit: int = 100) -> list[dict]:
        if not 1 <= limit <= 1000:
            raise ValueError("quarantine limit must be 1..1000")
        conn = self.database.connect()
        try:
            rows = conn.execute(
                "SELECT o.observation_id,o.canonical_event_id,o.event_name,o.source_bar_time,o.received_at,"
                "s.status AS disposition,s.recorded_at AS disposition_at,s.detail_json "
                "FROM project_a_renko_observations o JOIN project_a_renko_observation_state_history s "
                "ON s.state_id=(SELECT MAX(s2.state_id) FROM project_a_renko_observation_state_history s2 "
                "WHERE s2.observation_id=o.observation_id) ORDER BY o.received_at,o.observation_id LIMIT ?",
                (int(limit),),
            ).fetchall()
            result = []
            for row in rows:
                receipt = datetime.fromisoformat(row["received_at"].replace("Z", "+00:00"))
                grace_deadline = utc_z(receipt + timedelta(seconds=RENKO_REORDER_GRACE_SECONDS))
                eligible = [dict(case) for case in _eligible_cases_for_renko(conn, row["source_bar_time"])]
                result.append({
                    "observation_id": row["observation_id"],
                    "canonical_event_id": row["canonical_event_id"],
                    "event_name": row["event_name"],
                    "source_bar_time": row["source_bar_time"],
                    "received_at": row["received_at"],
                    "disposition": row["disposition"],
                    "disposition_at": row["disposition_at"],
                    "grace_deadline": grace_deadline,
                    "eligible_case_ids": [case["case_id"] for case in eligible],
                })
            return result
        finally:
            conn.close()

    def story_memory_health(self, story_id: str | None = None) -> list[dict]:
        conn = self.database.connect()
        try:
            if story_id is None:
                rows = conn.execute(
                    "SELECT * FROM project_a_story_memory_health ORDER BY story_id"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM project_a_story_memory_health WHERE story_id=?", (story_id,)
                ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def capability_status(self) -> dict[str, Any]:
        from project_a_capture_service.plans import E1_READ_IDS

        status = evidence_capabilities(E1_READ_IDS)
        return status

    def latest_story_state(self, story_id: str) -> dict | None:
        conn = self.database.connect()
        try:
            row = conn.execute(
                "SELECT * FROM project_a_story_state_history WHERE story_id=? "
                "ORDER BY state_id DESC LIMIT 1", (story_id,),
            ).fetchone()
            if row is None:
                return None
            return {
                "story_id": row["story_id"],
                "status": row["status"],
                "e1_count": row["e1_count"],
                "latest_analysis_id": row["latest_analysis_id"],
                "liquidity_baseline_analysis_id": row["liquidity_baseline_analysis_id"],
                "latest_grade": json.loads(row["latest_grade_json"]) if row["latest_grade_json"] else None,
                "decision": row["decision"],
                "recorded_at": row["recorded_at"],
                "actor": row["actor"],
                "closed_by_jones": row["status"] == "CLOSED",
            }
        finally:
            conn.close()

    def provider_attempts(self, job_id: str) -> list[dict]:
        conn = self.database.connect()
        try:
            return [
                {k: row[k] for k in ("attempt_id", "outcome", "started_at", "ended_at",
                                     "failure_code", "model")}
                for row in conn.execute(
                    "SELECT * FROM project_a_provider_attempts WHERE job_id=? ORDER BY started_at,attempt_id",
                    (job_id,),
                ).fetchall()
            ]
        finally:
            conn.close()

    def job_status_history(self, job_id: str) -> list[dict]:
        conn = self.database.connect()
        try:
            return [
                {k: row[k] for k in ("status", "recorded_at", "worker_id", "failure_code", "detail")}
                for row in conn.execute(
                    "SELECT * FROM project_a_analysis_job_status_history WHERE job_id=? ORDER BY status_id",
                    (job_id,),
                ).fetchall()
            ]
        finally:
            conn.close()

    def immutable_baseline(self, case_id: str) -> dict | None:
        conn = self.database.connect()
        try:
            row = conn.execute(
                "SELECT b.*,c.capture_manifest_sha256,c.captured_at FROM project_a_case_baselines b "
                "LEFT JOIN project_a_case_baseline_captures c ON c.case_id=b.case_id WHERE b.case_id=?", (case_id,)
            ).fetchone()
            return None if row is None else dict(row)
        finally:
            conn.close()

    def capture_for_job(self, job_id: str) -> dict | None:
        """Return the immutable capture receipt for a job, read-only."""
        conn = self.database.connect()
        try:
            row = conn.execute(
                "SELECT capture_id,job_id,completed_at,manifest_json,manifest_sha256,"
                "structured_evidence_json,image_manifest_json,capture_complete "
                "FROM project_a_analysis_captures WHERE job_id=?",
                (job_id,),
            ).fetchone()
            return None if row is None else dict(row)
        finally:
            conn.close()

    def story_mapping(self, case_id: str) -> dict | None:
        conn = self.database.connect()
        try:
            row = conn.execute("SELECT * FROM project_a_case_story_map WHERE case_id=?", (case_id,)).fetchone()
            return None if row is None else dict(row)
        finally:
            conn.close()

    def active_story(self) -> dict | None:
        conn = self.database.connect()
        try:
            story = _active_story(conn)
            return _bounded_story_context(conn, story["story_id"]) if story else None
        finally:
            conn.close()

    def health(self) -> list[dict]:
        conn = self.database.connect()
        try:
            return [dict(row) for row in conn.execute(
                "SELECT h.*,r.loaded_revision,r.process_started_at,r.reported_at "
                "FROM project_a_analysis_worker_health h LEFT JOIN project_a_analysis_worker_runtime r "
                "ON r.worker_id=h.worker_id ORDER BY h.worker_id"
            ).fetchall()]
        finally:
            conn.close()

    def audit(self, *, limit: int = 50) -> dict[str, Any]:
        if not 1 <= limit <= 500:
            raise ValueError("audit limit must be 1..500")
        conn = self.database.connect()
        try:
            all_rows = conn.execute(
                "SELECT * FROM project_a_analysis_audit ORDER BY audit_id"
            ).fetchall()
            previous = "0" * 64
            valid = True
            for row in all_rows:
                document = json.loads(row["document_json"])
                envelope = {
                    "recorded_at": row["recorded_at"], "story_id": row["story_id"],
                    "job_id": row["job_id"], "action": row["action"],
                    "document": document, "previous_hash": previous,
                }
                if row["previous_hash"] != previous or _sha(envelope) != row["record_hash"]:
                    valid = False
                    break
                previous = row["record_hash"]
            records = [
                {**dict(row), "document": json.loads(row["document_json"])}
                for row in all_rows[-limit:]
            ]
            for record in records:
                record.pop("document_json", None)
            return {"chain_valid": valid, "record_count": len(all_rows), "records": records}
        finally:
            conn.close()
