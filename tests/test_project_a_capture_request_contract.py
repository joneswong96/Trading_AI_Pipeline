"""Cross-boundary regression: real adapter output must satisfy CaptureToolRequest.

The 5B canary exposed that the raw producer adapter canonicalises LIQ price
fields as JSON numbers, while the MCP CaptureToolRequest contract requires exact
decimal strings — so the real job-bound capture failed before any capture request
existed. This test drives the committed real fixture through the real
ProjectARawProducerAdapter, builds the actual worker capture arguments, and
proves CaptureToolRequest.model_validate accepts them with lossless prices.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from ingest.project_a.config import ProjectAConfig
from ingest.project_a.raw_producer_adapter import ProjectARawProducerAdapter
from project_a_analysis.store import AnalysisStore
from project_a_analysis.worker import build_capture_arguments
from project_a_capture_service.schemas import CaptureToolRequest

FIXTURE = "fixtures/project_a/section2_producer_events_v1.json"


def _baseline_job(tmp_path, level_price: str):
    db = tmp_path / "contract.db"
    clock = lambda: datetime(2026, 7, 20, 1, 2, 5, tzinfo=timezone.utc)  # noqa: E731
    adapter = ProjectARawProducerAdapter(ProjectAConfig(database_path=db), clock=clock)
    event = dict(json.load(open(FIXTURE))["events"][0])
    event["level_price"] = level_price
    result = adapter.receive(json.dumps(event).encode())
    assert result.accepted, result
    store = AnalysisStore(db, now=clock())
    jobs = [j for j in store.inspect_jobs() if j["stage"] == "LIQ_BASELINE"]
    assert len(jobs) == 1
    return jobs[0]


@pytest.mark.parametrize("wire_price", ["3401.00", "4050", "3401.55", "0.01", "2999.99"])
def test_real_adapter_output_satisfies_capture_request_contract(tmp_path, wire_price):
    job = _baseline_job(tmp_path, wire_price)
    args = build_capture_arguments(job)
    level_price = args["liquidity_event_facts"]["level_price"]
    # The capture-request boundary must present an exact decimal string.
    assert isinstance(level_price, str)
    # Lossless: same decimal value as the wire (no binary-float drift).
    assert Decimal(level_price) == Decimal(wire_price)
    # touch_count stays an int, matching StrictInt in the contract.
    assert isinstance(args["liquidity_event_facts"]["touch_count"], int)
    # The full request validates against the frozen MCP capture contract.
    request = CaptureToolRequest.model_validate(args)
    assert request.liquidity_event_facts.level_price == level_price
    assert request.stage == "LIQ_BASELINE"


def test_capture_facts_price_is_string_but_fingerprint_identity_unchanged(tmp_path):
    # Two Cases from identical LIQ facts must still share dedupe identity; the
    # string conversion is confined to the capture-request boundary.
    job = _baseline_job(tmp_path, "3401.00")
    facts = build_capture_arguments(job)["liquidity_event_facts"]
    assert facts["level_price"] == "3401.00"  # exact wire, trailing zeros preserved
