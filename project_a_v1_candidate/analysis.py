"""Pure V1 analysis request/result shaping; no provider, browser, or database I/O."""
from __future__ import annotations
from datetime import datetime
from decimal import Decimal
from collections.abc import Mapping
from .dual_evidence import validate_bundle

def _time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))

def full_baseline(bundle: Mapping[str, object]) -> dict[str, object]:
    validate_bundle(bundle)
    return {"stage": "LIQ_BASELINE", "case": bundle["case"], "capture": bundle["capture"], "evidence": bundle,
            "product_decision": "WATCH — ENTRY NOT YET PERMITTED", "entry_gate": "E1_REQUIRED", "entry_decision": "WAIT"}

def e1_increment(previous: Mapping[str, object], e1: Mapping[str, object], updated_bundle: Mapping[str, object]) -> dict[str, object]:
    validate_bundle(updated_bundle)
    if e1.get("event") != "RENKO_E1":
        raise ValueError("only RENKO_E1 can create an incremental analysis")
    liq = previous["case"]["liq"]
    elapsed = Decimal(str((_time(e1["source_bar_time"]) - _time(liq["source_bar_time"])).total_seconds()))
    delta = Decimal(str(e1["signal_price"])) - Decimal(str(liq["market_price"]))
    atr = Decimal(str(liq["confirmed_5m_atr14"]))
    return {"stage": "E1_DELTA", "case_id": previous["case"]["case_id"], "e1_event_id": e1["event_id"],
            "elapsed_seconds": str(elapsed), "price_delta": str(delta), "speed_per_second": str(delta / elapsed),
            "magnitude_atr": str(delta / atr), "updated_evidence": updated_bundle,
            "what_changed": ["RENKO_E1 observed after LIQ"], "entry_gate": "E1_REVIEWED"}

def telegram_estimate(*, confidence: Decimal, decision: str, supporting: str, opposing: str,
                      direction: str) -> str:
    if not Decimal("0") <= confidence <= Decimal("1"):
        raise ValueError("confidence must be between zero and one")
    win = int((confidence * 100).quantize(Decimal("1")))
    if direction not in {"LONG", "SHORT"}:
        raise ValueError("direction must be LONG or SHORT")
    return (f"AI estimate only — not a calibrated win rate\n{direction} WIN%: {win}% | Lose%: {100 - win}%\n"
            f"Decision: {decision}\nSupport: {supporting}\nRisk: {opposing}")
