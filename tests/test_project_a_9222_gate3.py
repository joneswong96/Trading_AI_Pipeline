import time
from datetime import datetime, timezone

import pytest

from project_a_capture_service.cdp import (
    SCRIPT_ID, SCRIPT_VERSION, CaptureFailure,
)
from project_a_capture_service.cdp9222 import (
    Exact9222Adapter, REGISTRY, SCRIPT, SCRIPT_SHA256, Target9222, VENDOR_COMMIT,
)
from project_a_capture_service.capture import _fields_for
from project_a_capture_service.plans import PLAN_SHA256S, plan_for_stage
from project_a_capture_service.schemas import CAPTURE_PLAN_VERSION
from project_a_v1_candidate.dual_evidence import compare_overlapping_fields


class Fake9222:
    def __init__(self, targets, raw): self.targets, self.raw, self.calls = targets, raw, []
    def discover(self): return self.targets
    def evaluate(self, target, expression): self.calls.append((target, expression)); return self.raw[target.layout_id]


def target(entry, suffix="a"):
    return Target9222(suffix, f"https://www.tradingview.com/chart/{entry.layout_id}/", f"ws://127.0.0.1:9222/devtools/page/{suffix}", entry.layout_id)


def raw(entry):
    now = int(time.time())
    interval = {
        "15s": "15S", "1m": "1", "5m": "5", "15m": "15",
        "30m": "30", "1H": "60", "4H": "240",
    }
    chart_type = {"standard_candles": 1, "volume_candles": 19}

    def bar(at, value):
        return {
            "time": at, "open": value - 0.2, "high": value + 0.4,
            "low": value - 0.5, "close": value,
        }

    charts = []
    for index, (tf, kind) in enumerate(zip(entry.timeframes, entry.chart_types)):
        value = 3000.0 + index
        studies = []
        if entry.require_macd:
            studies.append({
                "description": "Moving Average Convergence Divergence",
                "short_description": "MACD",
                "plots": [
                    {"id": "macd", "type": "line"},
                    {"id": "signal", "type": "line"},
                    {"id": "histogram", "type": "histogram"},
                ],
                "current": [now, 1.3, 1.0, 0.3],
                "closed": [now - 60, 1.2, 1.0, 0.2],
                "previous_closed": [now - 120, 1.1, 1.0, 0.1],
            })
        charts.append({
            "symbol": f"{entry.feed}:{entry.symbol}",
            "interval": interval[tf],
            "chart_type": chart_type[kind],
            "current_bar": bar(now, value + 0.1),
            "closed_bar": bar(now - 60, value),
            "previous_closed_bar": bar(now - 120, value - 0.1),
            "recent_closed_bars": [
                bar(now - 60 * (offset + 1), value - offset * 0.1)
                for offset in range(25)
            ],
            "studies": studies,
        })
    return {
        "script_id": SCRIPT_ID,
        "script_version": SCRIPT_VERSION,
        "page_ready": True,
        "location_url": f"https://www.tradingview.com/chart/{entry.layout_id}/",
        "account_markers": [{
            "href": "/u/Jonesy_Wong/", "username": "Jonesy_Wong",
            "aria_label": "", "title": "", "text": "",
        }],
        "charts": charts,
    }


def test_exact_unique_binding_and_provenance():
    required = REGISTRY[:3]
    fake = Fake9222([target(e, str(i)) for i, e in enumerate(required)], {e.layout_id: raw(e) for e in required})
    got = Exact9222Adapter(fake).capture(required)
    assert [got["snapshots"][e.role].target.target_id for e in required] == ["0", "1", "2"]
    assert got["provenance"]["vendor_commit"] == VENDOR_COMMIT
    assert got["provenance"]["script_sha256"] == SCRIPT_SHA256
    assert all(call[1] == SCRIPT for call in fake.calls)


@pytest.mark.parametrize("targets,code", [([], "TARGET_MISSING"), ([target(REGISTRY[0]), target(REGISTRY[0], "b")], "TARGET_AMBIGUOUS")])
def test_required_missing_or_duplicate_is_bounded_failure(targets, code):
    with pytest.raises(CaptureFailure, match=code):
        Exact9222Adapter(Fake9222(targets, {})).capture(
            (REGISTRY[0],), strict_required=True
        )


@pytest.mark.parametrize("change", ["location_url", "symbol", "timeframe", "chart_type", "study"])
def test_wrong_identity_is_rejected(change):
    entry = REGISTRY[0]
    value = raw(entry)
    if change == "location_url":
        value["location_url"] = "wrong"
    elif change == "timeframe":
        value["charts"][0]["interval"] = "2"
    elif change == "study":
        value["charts"][0]["studies"][0]["description"] = "wrong"
    else:
        value["charts"][0][change] = "wrong"
    with pytest.raises(CaptureFailure):
        Exact9222Adapter(
            Fake9222([target(entry)], {entry.layout_id: value})
        ).capture((entry,), strict_required=True)


def test_optional_failure_unavailable_and_secret_rejected():
    optional = REGISTRY[3]
    got = Exact9222Adapter(Fake9222([], {})).capture((optional,))
    assert got["unavailable"][optional.role] == "TARGET_MISSING"
    value = raw(REGISTRY[0]); value["token"] = "nope"
    with pytest.raises(CaptureFailure, match="SECRET_SHAPED_FIELD"):
        Exact9222Adapter(
            Fake9222(
                [target(REGISTRY[0])],
                {REGISTRY[0].layout_id: value},
            )
        ).capture((REGISTRY[0],), strict_required=True)


def test_overlap_preserves_match_conflict_and_unavailable():
    assert [x["status"] for x in compare_overlapping_fields({"a": 1, "b": 2}, {"a": 1, "b": 3, "c": 4})] == ["MATCH", "CONFLICT", "UNAVAILABLE"]


def test_plan_16_hashes_and_bounded_delta():
    assert CAPTURE_PLAN_VERSION == "project_a.capture_plan/1.7"
    for stage in ("LIQ_BASELINE", "E1_DELTA"):
        assert PLAN_SHA256S[stage] and plan_for_stage(stage).version == CAPTURE_PLAN_VERSION
    ids = {x["request_id"] for x in plan_for_stage("E1_DELTA").structured_reads}
    assert "read_9222_xau_closed_ohlc_1m_5m" in ids and "read_9222_xau_closed_ohlc_15m_30m" not in ids


def test_real_adapter_shape_maps_to_exact_ohlc_and_macd_contracts():
    entry = REGISTRY[0]
    adapter = Exact9222Adapter(
        Fake9222([target(entry)], {entry.layout_id: raw(entry)})
    )
    captured = adapter.capture((entry,), strict_required=True)
    snapshot = captured["snapshots"][entry.role]
    requests = {
        item["request_id"]: item
        for item in plan_for_stage("LIQ_BASELINE").structured_reads
    }
    observed_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    ohlc = _fields_for(
        requests["read_9222_xau_closed_ohlc_1m_5m"],
        snapshot, observed_at, {}, allow_volume_candles=True,
    )
    macd = _fields_for(
        requests["read_9222_xau_macd_1m_5m"],
        snapshot, observed_at, {}, allow_volume_candles=True,
    )
    assert set(ohlc["close"]) == {"1m", "5m"}
    assert set(macd["histogram"]) == {"1m", "5m"}
    assert set(macd["previous_histogram"]) == {"1m", "5m"}
    assert ohlc["confirmed"] is macd["confirmed"] is True
