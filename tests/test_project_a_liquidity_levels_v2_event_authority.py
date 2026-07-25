"""Event-authority Liquidity Levels V2 capture acceptance.

SNR = Liquidity Levels V2: one authority, two provenance components — event_facts
(authoritative numeric touched-level facts from the immutable LIQ_V2 event) and
chart_confirmation (exact study presence + screenshot/view identity, no numeric
extraction). The TradingView study exposes no plot series, so the read must never
require plot values and must fail closed only on identity/binding/freshness.
"""
from __future__ import annotations

import pytest

from project_a_capture_service.cdp import CaptureFailure

from tests.test_project_a_capture_service import FakeBackend, engine, request, study

LL2 = "read_9333_xau_liquidity_levels_v2"


def _capture_ll2(tmp_path, mutate=None):
    backend = FakeBackend()
    ch5 = backend.states["xau_intraday"]["charts"][1]  # 5m standard-candles pane
    # Make the fake Liquidity Levels V2 study look like the live one: a drawing
    # study with no plot series and no closed/current values.
    for s in ch5["studies"]:
        if "Liquidity Levels V2" in s["description"]:
            s["plots"] = []
            s["closed"] = None
            s["current"] = None
            s["previous_closed"] = None
    if mutate:
        mutate(ch5)
    capture, _ = engine(tmp_path, backend)
    package = capture.capture(request())
    return next(r for r in package.structured["structured_evidence"]["structured_read_results"]
                if r["request_id"] == LL2)


def test_event_facts_are_the_numeric_touched_level_authority(tmp_path):
    ll2 = _capture_ll2(tmp_path)
    facts = ll2["fields"]["event_facts"]
    assert facts["level_price"] == "3401.00"          # exact string from the LIQ_V2 event
    assert facts["level_id"] == "liq1_" + "1" * 64
    assert facts["side"] == "ASK" and facts["touch_count"] == 1
    assert facts["producer_id"] == "LIQ_V2" and facts["producer_revision"] == "9"
    assert facts["provenance"] == "IMMUTABLE_LIQ_V2_CANONICAL_EVENT"
    assert facts["authority"] == "TOUCHED_LEVEL_ONLY_NOT_A_COMPLETE_LEVEL_MAP"


def test_chart_confirmation_is_presence_and_screenshot_only(tmp_path):
    conf = _capture_ll2(tmp_path)["fields"]["chart_confirmation"]["5m"]
    assert conf["study_present"] is True
    assert "Liquidity Levels V2" in conf["study_identity"]
    assert conf["chart_type"] == "standard_candles" and conf["timeframe"] == "5m"
    assert conf["layout_id"] == "cpPWuLlN" and conf["symbol"] == "ICMARKETS:XAUUSD"
    assert conf["screenshot_evidence_id"] == "screenshot_9333_xau_intraday"
    assert conf["extraction"] == "PRESENCE_AND_SCREENSHOT_ONLY"


def test_no_plot_series_values_are_required_and_empty_plots_ok(tmp_path):
    ll2 = _capture_ll2(tmp_path)  # study already has plots=[] / closed=None
    assert ll2["status"] == "COMPLETED"
    assert set(ll2["fields"]) == {"event_facts", "chart_confirmation", "confirmed"}
    assert "levels" not in ll2["fields"] and "momentum" not in ll2["fields"]


def test_missing_study_fails_closed(tmp_path):
    def drop(ch5):
        ch5["studies"] = [s for s in ch5["studies"] if "Liquidity Levels V2" not in s["description"]]
    with pytest.raises(CaptureFailure):
        _capture_ll2(tmp_path, mutate=drop)


def test_ambiguous_study_fails_closed(tmp_path):
    def dup(ch5):
        extra = study("Liquidity Levels V2 duplicate pane")
        extra["plots"] = []
        ch5["studies"].append(extra)
    with pytest.raises(CaptureFailure):
        _capture_ll2(tmp_path, mutate=dup)


def test_wrong_study_identity_fails_closed(tmp_path):
    def rename(ch5):
        for s in ch5["studies"]:
            if "Liquidity Levels V2" in s["description"]:
                s["description"] = s["short_description"] = "Some Other Levels Study"
    with pytest.raises(CaptureFailure):
        _capture_ll2(tmp_path, mutate=rename)


def test_event_facts_and_chart_confirmation_are_not_two_votes(tmp_path):
    ll2 = _capture_ll2(tmp_path)
    # One read, one evidence object, two provenance components — not two SNR votes.
    from project_a_capture_service.plans import plan_for_stage
    ll2_reads = [r for r in plan_for_stage("LIQ_BASELINE").structured_reads
                 if r["read_kind"] == "LIQUIDITY_LEVELS_V2"]
    assert len(ll2_reads) == 1
    assert set(ll2["fields"]) == {"event_facts", "chart_confirmation", "confirmed"}
    # event_facts is the numeric authority; chart_confirmation carries no numeric levels.
    assert "level_price" in ll2["fields"]["event_facts"]
    assert "level_price" not in ll2["fields"]["chart_confirmation"]["5m"]


def test_capture_does_not_fabricate_nearby_levels_or_a_level_map(tmp_path):
    facts = _capture_ll2(tmp_path)["fields"]["event_facts"]
    # Only facts genuinely present in the LIQ_V2 event contract — no invented
    # nearby levels, zones, clusters, confluence, or complete chart-level map.
    for forbidden in ("levels", "zones", "clusters", "confluence", "nearby", "level_map"):
        assert forbidden not in facts
