from __future__ import annotations

from pathlib import Path

from project_a.case_database import ACTIVE_CASE_DATABASE
from project_a_simulation import SIMULATION_LABEL
from project_a_simulation.spy_swing_acceptance import run


def test_disabled_spy_swing_acceptance_is_shadow_only_and_position_lifecycle_is_idempotent():
    result = run()
    assert result["label"] == SIMULATION_LABEL
    assert Path(result["database"]) != ACTIVE_CASE_DATABASE
    assert result["market_analysis"] is result["live_mcp"] is result["screenshots"] is False
    assert result["provider_called"] is result["outputs_dispatched"] is False
    assert result["alert"]["accepted"] and result["alert"]["deduped_replay"]
    assert result["position"] == {"candidate_id": result["position"]["candidate_id"], "direction": "LONG", "target_price": None, "expiry_time": None, "origin": "CODEX_SIMULATION", "status": "CLOSED", "close_reason": "CODEX_SIMULATION", "close_idempotent": True}
    assert result["evidence_counts"] == {"project_a_shadow_alert_identity_v2_events": 1, "project_a_cases": 0, "project_a_liq_research_requests": 0, "project_a_analysis_captures": 0, "project_a_durable_outputs": 0, "project_a_position_v2_candidates": 1, "project_a_position_v2_close_evidence": 1}
