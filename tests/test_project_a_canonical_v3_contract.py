from __future__ import annotations

import json
from pathlib import Path

import pytest

from project_a.numeric_state import NumericStateError, parse_numeric_event
from project_a_ingress.app import _strip_and_authenticate


ROOT = Path(__file__).parents[1]
REFERENCE = ROOT / "fixtures/project_a/section2_producer_events_v1.json"


def test_reference_touch_is_the_exact_canonical_project_a_shape():
    event = json.loads(REFERENCE.read_text(encoding="utf-8"))["events"][0]
    parsed = parse_numeric_event(event)
    assert parsed.event == "LIQ_TOUCH"
    assert parsed.data["schema"] == "project_a.liquidity_event/1.0"
    assert parsed.data["producer_id"] == "LIQ_V2"
    assert parsed.data["producer_revision"] == "9"
    assert parsed.data["lifecycle"] == "HIT"
    assert parsed.data["symbol"] == "XAUUSD"
    assert parsed.data["feed"] == "ICMARKETS"
    assert parsed.data["anchor_timeframe"] == "5m"
    assert parsed.data["confirmed"] is True


def test_auth_envelope_is_stripped_before_exact_parse():
    event = json.loads(REFERENCE.read_text(encoding="utf-8"))["events"][0]
    body = json.dumps({"__project_a_auth": "non-secret-test-auth", **event}, separators=(",", ":")).encode()
    stripped, error = _strip_and_authenticate(body, "non-secret-test-auth")
    assert error is None
    assert b"__project_a_auth" not in stripped
    parsed = parse_numeric_event(stripped)
    assert parsed.event == "LIQ_TOUCH"


def test_lightweight_v3_business_object_remains_noncanonical_and_fails_closed():
    lightweight = {
        "engine": "LIQ_V2", "event": "TOUCH", "side": "ASK", "tf": "5",
        "price": "3401.00", "mtf": "3/4", "touches": 1,
    }
    with pytest.raises(NumericStateError):
        parse_numeric_event(lightweight)
