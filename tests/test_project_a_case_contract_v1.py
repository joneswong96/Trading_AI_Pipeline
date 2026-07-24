from __future__ import annotations

from datetime import datetime, timezone

from project_a.case_contract import (
    CASE_CONTRACT_VERSION,
    CASE_STATES,
    CASE_TERMINAL_STATES,
    CASE_TTL_SECONDS,
    RENKO_MATERIAL_EVENTS,
    RUNTIME_STATUS,
    case_creation_rejection,
    is_case_creation_event,
)
from project_a_analysis.store import enqueue_analysis_trigger


def _valid_liq() -> dict[str, object]:
    return {
        "canonical_event_id": "evt1_" + "a" * 64,
        "event": "LIQ_TOUCH",
        "producer_id": "LIQ_V2",
        "producer_revision": "9",
        "symbol": "XAUUSD",
        "feed": "ICMARKETS",
        "anchor_timeframe": "5m",
        "confirmed": True,
        "touch_count": 1,
    }


def test_case_contract_freezes_v1_vocabulary_and_shadow_ttl():
    assert CASE_CONTRACT_VERSION == "project_a.case_contract/1.0"
    assert RUNTIME_STATUS == "APPROVED_AUTHORITY_NOT_IMPLEMENTED"
    assert CASE_TTL_SECONDS == 60 * 60
    assert {"BASELINE_PENDING", "ACTIVE", "THESIS_READY", "WAITING_JONES", "ENTERED", "SKIPPED", "CLOSED"} <= CASE_STATES
    assert {"REJECTED", "EXPIRED", "INVALIDATED", "CLOSED"} == CASE_TERMINAL_STATES
    assert RENKO_MATERIAL_EVENTS == {"RENKO_E1", "RENKO_E2", "RENKO_MAIN", "RENKO_FIRE", "RENKO_RESET"}


def test_only_confirmed_liq_v2_revision_9_xauusd_5m_touch_can_create_case():
    event = _valid_liq()
    assert is_case_creation_event(event)
    for field, value in (
        ("event", "EXP_UP"), ("producer_id", "EXP_V3"), ("producer_revision", "8"),
        ("symbol", "USTEC"), ("feed", "OTHER"), ("anchor_timeframe", "1m"),
        ("confirmed", False), ("touch_count", 0),
    ):
        candidate = dict(event)
        candidate[field] = value
        assert case_creation_rejection(candidate) == "CASE_CREATION_NOT_AUTHORIZED"


def test_analysis_store_boundary_rejects_direct_non_authoritative_liq_without_db_access():
    direct = _valid_liq()
    direct["producer_revision"] = "8"
    result = enqueue_analysis_trigger(
        object(), canonical_event=direct, recorded_at=datetime.now(timezone.utc),
    )
    assert result == {"queued": False, "reason": "CASE_CREATION_NOT_AUTHORIZED"}
