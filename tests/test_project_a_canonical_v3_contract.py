from __future__ import annotations

import json
from pathlib import Path

import pytest

from project_a.numeric_state import NumericStateError, parse_numeric_event
from project_a_ingress.app import _strip_and_authenticate


ROOT = Path(__file__).parents[1]
REFERENCE = ROOT / "fixtures/project_a/section2_producer_events_v1.json"
PINE_FIXTURE = ROOT / "fixtures/project_a/canonical_v3_touch_from_pine_v1.json"
PINE_SOURCE = ROOT / "docs/project_a/Liquidity_Levels_V3_canonical_v6.pine"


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


def test_proposed_pine_touch_fixture_passes_the_same_validator_and_is_deterministic():
    event = json.loads(PINE_FIXTURE.read_text(encoding="utf-8"))
    first = parse_numeric_event(event)
    second = parse_numeric_event(json.dumps(event, separators=(",", ":")))
    assert first.event == "LIQ_TOUCH"
    assert first.data["lifecycle"] == "HIT"
    assert first.canonical_event_id == second.canonical_event_id
    assert first.producer_key == second.producer_key


def test_pine_source_has_no_secret_and_test_path_cannot_emit():
    source = PINE_SOURCE.read_text(encoding="utf-8")
    assert 'input.string("", "Project A auth"' in source
    assert not __import__("re").search(r"[A-Za-z0-9_-]{40,}", source)
    assert max(map(len, source.splitlines())) <= 1000
    assert 'alert(f_alertJson("LIQ_TOUCH", lv)' in source
    assert 'alert(f_alertJson("LIQ_REJECT", lv)' in source
    assert 'alert(f_alertJson("LIQ_BREAK", lv)' in source
    assert 'alert(f_alertJson("LIQ_APPROACH", readyLv)' in source
    assert 'alert(f_alertJson("PRIME_HIT"' not in source
    test_start = source.index("var bool testAlertSent")
    test_end = source.index("// ============================================================================\n// FINAL SELECTION", test_start)
    test_block = source[test_start:test_end]
    assert "alert(" not in test_block
    assert '"event":"TEST"' not in source


def test_lightweight_v3_business_object_remains_noncanonical_and_fails_closed():
    lightweight = {
        "engine": "LIQ_V2", "event": "TOUCH", "side": "ASK", "tf": "5",
        "price": "3401.00", "mtf": "3/4", "touches": 1,
    }
    with pytest.raises(NumericStateError):
        parse_numeric_event(lightweight)
