"""Strict, versioned CONTROLLED_CANARY producer envelopes.

These are valid Project A producer envelopes (a real producer could emit the same
shape) carrying deterministic ``canary-<run_id>`` identities and current
timestamps. They are never presented as natural market evidence, are only ever
delivered to an isolated canary ingress, and only ever land in an isolated canary
database. No production event switch is created.
"""
from __future__ import annotations

from datetime import datetime, timezone


def _z(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S") + "Z"


def liq_touch_event(*, run_id: str, now: datetime, level_price: str = "4050.00",
                    market_price: str = "4050.50") -> dict:
    """LIQ_V2 / revision 9 / LIQ_TOUCH — the sole Case/Story creator."""
    source_time = _z(now)
    pivot_time = _z(now)
    return {
        "schema": "project_a.liquidity_event/1.0",
        "producer_id": "LIQ_V2",
        "producer_revision": "9",
        "event_id": f"canary-{run_id}-liq-1",
        "event": "LIQ_TOUCH",
        "symbol": "XAUUSD",
        "feed": "ICMARKETS",
        "anchor_timeframe": "5m",
        "source_bar_time": source_time,
        "confirmed": True,
        "freshness_status": "FRESH",
        "side": "ASK",
        "source_creation_identity": {
            "source_family": "BODY_PIVOT",
            "source_timeframe": "5m",
            "source_pivot_time": pivot_time,
            "source_sequence": 17,
        },
        "created_at_source": pivot_time,
        "level_version": "1",
        "level_price": level_price,
        "market_price": market_price,
        "tick_size": "0.01",
        "grade": "PRIME",
        "lifecycle": "HIT",
        "mtf_confluence": 4,
        "touch_count": 1,
        "level_freshness_status": "FRESH",
        "market_price_freshness_status": "FRESH",
        "confirmed_5m_atr14": "4.00",
        "atr_confirmed": True,
        "atr_freshness_status": "FRESH",
    }


def renko_e1_event(*, run_id: str, now: datetime, signal_price: str = "4049.60",
                   sequence: int = 1) -> dict:
    """RENKO_V3_SNIPER / revision 1 / RENKO_E1 — post-LIQ incremental delta."""
    return {
        "schema": "project_a.renko_event/1.0",
        "producer_id": "RENKO_V3_SNIPER",
        "producer_revision": "1",
        "event_id": f"canary-{run_id}-renko-e1-{sequence}",
        "event": "RENKO_E1",
        "symbol": "XAUUSD",
        "feed": "ICMARKETS",
        "timeframe": "5s",
        "source_bar_time": _z(now),
        "confirmed": True,
        "freshness_status": "FRESH",
        "stage": "E1",
        "direction": "DOWN",
        "signal_price": signal_price,
        "cycle_id": f"canary-{run_id}-cycle-{sequence}",
        "event_sequence": sequence,
        "e1_age_bars": 0,
        "e2_age_bars": 0,
        "main_age_bars": 0,
    }
