"""Jones-approved Baseline/E1 product result contract.

The module is deliberately pure: it defines result semantics and evidence
ownership without opening databases, calling providers, or performing capture.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Mapping


BASELINE_ENTRY_GATE = "E1_REQUIRED"
E1_ENTRY_GATE = "E1_REVIEWED"
ANALYSIS_STATUSES = frozenset(("COMPLETE", "INCOMPLETE_EVIDENCE", "ANALYSIS_DELAYED"))
ENTRY_DECISIONS = frozenset(("IN", "WAIT", "OUT"))
TRAJECTORY_FIELDS = (
    "event_received_at",
    "case_loaded_or_created_at",
    "evidence_started_at",
    "evidence_ready_at",
    "analysis_started_at",
    "analysis_completed_at",
    "result_persisted_at",
    "notification_ready_at",
)

# This is a field-classification contract, not a second market-data model.
EVIDENCE_CONTRACT = {
    "immutable_case_fact": (
        "liquidity_event_facts", "level_id", "level_version", "level_price",
        "side", "touch_count", "source_bar_time",
    ),
    "numeric_market_context": (
        "current_price", "closed_ohlc", "expansion", "macd", "dxy", "bar_freshness",
    ),
    "visual_context": (
        "screenshots", "study_presence", "market_structure", "touch_reaction",
    ),
    "analysis_result": (
        "grade", "entry_gate", "entry_decision", "supporting_evidence",
        "opposing_evidence", "invalidation", "rationale",
    ),
    "incremental_delta": (
        "e1_event_facts", "what_changed", "previous_story_state", "e1_count",
    ),
    "provenance_latency": TRAJECTORY_FIELDS,
    "optional_future": ("macd_1m_numeric", "expansion_1m_numeric"),
}


def trajectory_template(*, event_received_at: str | None = None,
                        case_loaded_or_created_at: str | None = None) -> dict[str, str | None]:
    """Return the complete trajectory shape without inventing measurements."""
    value = {field: None for field in TRAJECTORY_FIELDS}
    value["event_received_at"] = event_received_at
    value["case_loaded_or_created_at"] = case_loaded_or_created_at
    return value


def _timestamp(value: object, field: str) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError(f"{field} must be RFC3339 UTC or null")
    try:
        return datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ValueError(f"{field} must be RFC3339 UTC or null") from exc


def validate_trajectory(trajectory: Mapping[str, object]) -> None:
    if set(trajectory) != set(TRAJECTORY_FIELDS):
        raise ValueError("trajectory fields must be complete and exact")
    previous: datetime | None = None
    for field in TRAJECTORY_FIELDS:
        current = _timestamp(trajectory[field], field)
        if current is not None and previous is not None and current < previous:
            raise ValueError("trajectory timestamps must be monotonic where present")
        if current is not None:
            previous = current


def validate_analysis_result(result: Mapping[str, object]) -> None:
    """Enforce product semantics after structural JSON-schema validation."""
    stage = result.get("stage")
    if result.get("expected_direction") not in {"LONG", "SHORT"}:
        raise ValueError("expected_direction must be LONG or SHORT")
    if result.get("setup_hypothesis", "MIXED") not in {"REJECTION", "BREAKOUT_CONTINUATION", "MIXED"}:
        raise ValueError("setup_hypothesis is invalid")
    decision = result.get("entry_decision")
    status = result.get("analysis_status")
    if decision not in ENTRY_DECISIONS:
        raise ValueError("entry_decision is invalid")
    if status not in ANALYSIS_STATUSES:
        raise ValueError("analysis_status is invalid")
    if stage == "LIQ_BASELINE":
        if result.get("entry_gate") != BASELINE_ENTRY_GATE:
            raise ValueError("Baseline entry_gate must be E1_REQUIRED")
        if decision != "WAIT":
            raise ValueError("Baseline entry_decision must be WAIT until post-LIQ E1")
    elif stage == "E1_DELTA":
        if result.get("entry_gate") != E1_ENTRY_GATE:
            raise ValueError("E1 entry_gate must be E1_REVIEWED")
        changes = result.get("what_changed")
        if not isinstance(changes, list) or not changes:
            raise ValueError("every valid E1 requires an auditable what_changed result")
    else:
        raise ValueError("analysis stage is unsupported")
    if (
        status != "COMPLETE"
        or result.get("evidence_freshness") != "FRESH"
        or result.get("grade") == "UNGRADABLE"
    ) and decision != "WAIT":
        raise ValueError("missing, stale, ambiguous, or delayed evidence must fail closed to WAIT")
    trajectory = result.get("trajectory")
    if not isinstance(trajectory, Mapping):
        raise ValueError("trajectory is required")
    validate_trajectory(trajectory)


def with_result_availability(result: Mapping[str, Any], *, persisted_at: str) -> dict[str, Any]:
    """Record only actual persistence/availability timestamps at persistence time."""
    value = dict(result)
    trajectory = dict(value["trajectory"])
    if trajectory["result_persisted_at"] is None:
        trajectory["result_persisted_at"] = persisted_at
    if trajectory["notification_ready_at"] is None:
        trajectory["notification_ready_at"] = persisted_at
    value["trajectory"] = trajectory
    validate_analysis_result(value)
    return value
