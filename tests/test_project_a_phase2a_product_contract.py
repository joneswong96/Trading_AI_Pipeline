"""Phase 2A product authority: Baseline/E1 semantics without live I/O."""
from __future__ import annotations

import json

import pytest

from project_a.case_contract import case_creation_rejection
from project_a.product_contract import (
    BASELINE_ENTRY_GATE,
    E1_ENTRY_GATE,
    EVIDENCE_CONTRACT,
    trajectory_template,
    validate_analysis_result,
)
from project_a_analysis.capability import degraded_evidence_gate, evidence_capabilities
from project_a_capture_service.plans import E1_READ_IDS, plan_for_stage
from tests import test_project_a_analysis_worker as worker_tests


def _result(stage: str, *, grade: str = "A", decision: str = "WAIT",
            status: str = "COMPLETE", freshness: str = "FRESH", changes=None):
    return {
        "story_id": "story_" + "a" * 32,
        "analysis_id": "analysis_" + "b" * 32,
        "parent_analysis_id": None,
        "stage": stage,
        "e1_count": 0 if stage == "LIQ_BASELINE" else 1,
        "expected_direction": "SHORT",
        "grade": grade,
        "probability_band": "VERY_HIGH",
        "entry_gate": BASELINE_ENTRY_GATE if stage == "LIQ_BASELINE" else E1_ENTRY_GATE,
        "entry_decision": decision,
        "analysis_status": status,
        "supporting_evidence": ["bounded verified evidence"],
        "opposing_evidence": [],
        "material_changes": [] if stage == "LIQ_BASELINE" else list(changes or ["new E1"]),
        "what_changed": [] if stage == "LIQ_BASELINE" else list(changes or ["new E1"]),
        "inherited_thesis": "immutable liquidity thesis",
        "invalidation": "verified break beyond the LIQ level",
        "confidence": 0.9,
        "evidence_freshness": freshness,
        "trajectory": trajectory_template(),
        "rationale": "contract test result",
    }


def test_liq_only_case_creation_and_pre_liq_e1_has_no_story(tmp_path):
    assert case_creation_rejection({"event": "RENKO_E1"}) == "CASE_CREATION_NOT_AUTHORIZED"
    _, clock, ingest, store, _, _, _ = worker_tests.make_system(tmp_path)
    assert ingest.receive(worker_tests.raw(worker_tests.e1(1))).accepted
    assert store.active_cases(at=clock.value) == []
    assert store.active_story() is None


def test_baseline_keeps_a_grade_but_requires_e1_and_wait():
    baseline = _result("LIQ_BASELINE", grade="A", decision="WAIT")
    validate_analysis_result(baseline)
    assert baseline["grade"] == "A"
    assert baseline["entry_gate"] == "E1_REQUIRED"
    with pytest.raises(ValueError, match="Baseline entry_decision"):
        validate_analysis_result({**baseline, "entry_decision": "IN"})


@pytest.mark.parametrize("decision", ["IN", "WAIT", "OUT"])
def test_post_liq_e1_can_make_each_entry_decision(decision):
    validate_analysis_result(_result("E1_DELTA", decision=decision))


def test_e1_no_material_change_is_an_auditable_incremental_result():
    result = _result("E1_DELTA", changes=["NO_MATERIAL_CHANGE"])
    result["material_changes"] = []
    validate_analysis_result(result)
    assert result["what_changed"] == ["NO_MATERIAL_CHANGE"]


def test_missing_stale_or_timeout_evidence_never_returns_in():
    with pytest.raises(ValueError, match="fail closed"):
        validate_analysis_result(_result("E1_DELTA", decision="IN", freshness="STALE"))
    with pytest.raises(ValueError, match="fail closed"):
        validate_analysis_result(_result("E1_DELTA", decision="IN", status="ANALYSIS_DELAYED"))


def test_optional_1m_does_not_block_entry_without_rewriting_opportunity_grade():
    gate = degraded_evidence_gate(
        {"grade": "A+", "entry_decision": "IN"}, evidence_capabilities(E1_READ_IDS)
    )
    assert gate["effective_grade"] == "A+"
    assert gate["effective_entry_decision"] == "IN"
    assert gate["capped"] is False


def test_e1_is_bounded_delta_and_references_baseline_previous_state_and_count(tmp_path):
    _, clock, ingest, store, _, _, worker = worker_tests.make_system(tmp_path)
    assert ingest.receive(worker_tests.raw(worker_tests.liq())).accepted
    assert worker.tick()["status"] == "COMPLETED"
    case = store.active_cases(at=clock.value)[0]
    first = worker_tests.e1(1)
    assert ingest.receive(worker_tests.raw(first)).accepted
    assert worker.tick()["status"] == "COMPLETED"
    assert ingest.receive(worker_tests.raw(first)).deduped
    assert [p["e1_count"] for p in store.case_renko_projections(case["case_id"])] == [1]
    jobs = [j for j in store.inspect_jobs() if j["stage"] == "E1_DELTA"]
    assert len(jobs) == 1 and jobs[0]["capture_scope"] == "BOUNDED_DELTA"
    context = json.loads(jobs[0]["request_context_json"])
    assert context["baseline_analysis_id"] and context["parent_analysis_id"]
    assert {r["request_id"] for r in context["capture"]["accepted_request"]["structured_reads"]} == E1_READ_IDS
    assert store.latest_story_state(case["story_id"])["e1_count"] == 1


def test_ordinary_e1_does_not_request_baseline_liquidity_or_htf_reanalysis():
    baseline = plan_for_stage("LIQ_BASELINE")
    delta = plan_for_stage("E1_DELTA")
    assert delta.capture_scope == "BOUNDED_DELTA"
    assert {item["request_id"] for item in delta.structured_reads} == E1_READ_IDS
    assert "read_9333_xau_liquidity_levels_v2" not in E1_READ_IDS
    assert len(delta.screenshots) < len(baseline.screenshots)


def test_hybrid_evidence_authority_and_trajectory_monotonicity():
    assert "level_price" in EVIDENCE_CONTRACT["immutable_case_fact"]
    assert "macd_1m_numeric" in EVIDENCE_CONTRACT["optional_future"]
    assert "screenshots" in EVIDENCE_CONTRACT["visual_context"]
    trajectory = trajectory_template(
        event_received_at="2026-07-26T00:00:00.000Z",
        case_loaded_or_created_at="2026-07-26T00:00:01.000Z",
    )
    valid = _result("LIQ_BASELINE")
    valid["trajectory"] = trajectory
    validate_analysis_result(valid)
    invalid = {**trajectory, "evidence_started_at": "2026-07-25T23:59:59.000Z"}
    with pytest.raises(ValueError, match="monotonic"):
        validate_analysis_result({**valid, "trajectory": invalid})
