"""Pure, non-runtime authority for Project A Case Contract V1.

This module deliberately owns vocabulary and admission checks only. It creates
no Case, opens no database, performs no I/O, and has no provider, writer, or
broker capability. Runtime materialisation is deferred to a later prompt.
"""
from __future__ import annotations

from collections.abc import Mapping


CASE_CONTRACT_VERSION = "project_a.case_contract/1.0"
RUNTIME_STATUS = "APPROVED_AUTHORITY_PARTIALLY_IMPLEMENTED"
# A Story is not a timer.  A Case remains eligible until Jones explicitly
# records ENTERED or SKIPPED (both are materialised as CLOSED by the store).
CASE_TERMINAL_STATES = frozenset(("CLOSED",))
CASE_STATES = frozenset((
    "BASELINE_PENDING", "ACTIVE", "CONTINUE_WATCHING", "NO_CHANGE",
    "THESIS_READY", "REJECTED", "EXPIRED", "INVALIDATED",
    "TECHNICAL_FAILURE", "WAITING_JONES", "ENTERED", "SKIPPED", "CLOSED",
    "SUPERSEDED",
))
RENKO_MATERIAL_EVENTS = frozenset((
    "RENKO_E1", "RENKO_E2", "RENKO_MAIN", "RENKO_FIRE", "RENKO_RESET",
))


def case_creation_rejection(event: Mapping[str, object]) -> str | None:
    """Return a stable reason unless *event* is the sole Case-creation trigger.

    Freshness and age are ingress concerns. The store repeats the immutable
    producer/symbol/feed/timeframe/confirmation/touch identity checks so a
    direct internal caller cannot create a Case with an arbitrary LIQ_TOUCH.
    """
    required = {
        "event": "LIQ_TOUCH",
        "producer_id": "LIQ_V2",
        "producer_revision": "9",
        "symbol": "XAUUSD",
        "feed": "ICMARKETS",
        "anchor_timeframe": "5m",
        "confirmed": True,
    }
    for field, expected in required.items():
        actual = event.get(field)
        if field == "producer_revision":
            actual = str(actual)
        if actual != expected:
            return "CASE_CREATION_NOT_AUTHORIZED"
    touch_count = event.get("touch_count")
    if isinstance(touch_count, bool) or not isinstance(touch_count, int) or touch_count < 1:
        return "CASE_CREATION_NOT_AUTHORIZED"
    return None


def is_case_creation_event(event: Mapping[str, object]) -> bool:
    """True only for the approved LIQ_V2/R9 confirmed XAUUSD 5m LIQ touch."""
    return case_creation_rejection(event) is None
