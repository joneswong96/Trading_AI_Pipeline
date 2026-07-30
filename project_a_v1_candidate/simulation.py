"""Offline, non-persistent Baseline simulation renderer for product review."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .analysis import full_baseline
from .dual_evidence import overlapping_field_report, validate_bundle


ROOT = Path(__file__).parents[1]


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def render_simulation(bundle: dict[str, Any], event: dict[str, Any]) -> dict[str, Any]:
    """Return a review document only; it creates no Case and calls no provider."""
    validate_bundle(bundle)
    baseline = full_baseline(bundle)
    liq = {key: event.get(key) for key in (
        "event_id", "event", "side", "source_bar_time", "level_price", "market_price",
        "symbol", "feed", "anchor_timeframe", "touch_count", "grade", "lifecycle",
        "confirmed", "confirmed_5m_atr14",
    )}
    screenshots = [{
        "fixture_metadata": value,
        "artifact_status": "UNAVAILABLE",
        "reason": "fixture has metadata only; no image pixels or manifest identity",
    } for value in bundle["fixed_9333"]["screenshots"]]
    targets = bundle["mcp_9222"]["targets"]
    unavailable = []
    for target in targets:
        for field, value in target["fields"].items():
            if value is None:
                unavailable.append({"role": target["role"], "field": field, "status": "UNAVAILABLE"})
    unavailable += [
        {"role": "screenshots", "field": "expansion_shape_and_force", "status": "UNAVAILABLE"},
        {"role": "screenshots", "field": "spatial_price_action", "status": "UNAVAILABLE"},
        {"role": "9333", "field": "complete_ohlc_dxy_renko_snapshot", "status": "UNAVAILABLE"},
    ]
    reasons = [
        "LIQ_TOUCH_CONFIRMED", "XAU_5M_QUOTE_MATCH", "LEVEL_DISTANCE_0_50",
        "PIXEL_EVIDENCE_NOT_PRESENT", "MTF_STRUCTURED_EVIDENCE_PARTIAL",
        "DXY_MACD_UNAVAILABLE", "RENKO_STUDY_VALUES_UNAVAILABLE",
    ]
    return {
        "simulation": True,
        "simulation_disclaimer": "Fixture-only, non-persistent review. No live Case, provider, browser, CDP, Telegram, or runtime was used.",
        "case": {"case_id": bundle["case"]["case_id"], "canonical_event_id": bundle["case"]["canonical_event_id"], "liq": liq},
        "capture": {**bundle["capture"], "sources": ["fixture screenshot metadata", "9333 fixture", "9222 candidate fixture"]},
        "screenshots": screenshots,
        "structured_evidence": {"fixed_9333": bundle["fixed_9333"], "mcp_9222": targets, "overlaps": overlapping_field_report(bundle)},
        "unavailable": unavailable,
        "full_baseline": {
            **baseline,
            "market_story": "Confirmed XAUUSD 5m LIQ_TOUCH occurred below an ASK liquidity level; the fixture shows matching 5m quote observations but incomplete context.",
            "supporting_evidence": ["Confirmed LIQ_TOUCH", "9333/9222 XAU 5m last, bid and ask match", "event market price is 0.50 below ASK level"],
            "opposing_evidence": ["No screenshot pixels", "No complete 9333 MTF/DXY/Renko fixture", "DXY MACD and Renko study values unavailable"],
            "uncertain_evidence": unavailable,
            "reason_codes": reasons,
            "next_e1_recheck": ["newly bound XAU 5m quote/OHLC/MACD", "DXY context and status", "Renko E1 identity/time/price", "all 9333/9222 conflicts", "fresh screenshot artifacts and settings-panel exclusion"],
        },
        "telegram_preview": "SIMULATION\nBaseline: WATCH — ENTRY NOT YET PERMITTED\nWAITING FOR E1\nReasons: confirmed LIQ_TOUCH; matching XAU 5m quote observations; evidence remains partial (no screenshot pixels, incomplete MTF/DXY/Renko).",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true", help="emit raw JSON only")
    args = parser.parse_args()
    bundle = _load(ROOT / "fixtures/project_a/dual_evidence_v1.json")
    events = _load(ROOT / "fixtures/project_a/section2_producer_events_v1.json")["events"]
    event = next(item for item in events if item["event_id"] == bundle["case"]["canonical_event_id"])
    result = render_simulation(bundle, event)
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print("SIMULATION FULL BASELINE")
        print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
