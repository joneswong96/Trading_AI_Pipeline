from __future__ import annotations

from pathlib import Path

from project_a.case_database import ACTIVE_CASE_DATABASE
from project_a_simulation import SIMULATION_LABEL
from project_a_simulation.e1_acceptance import run


def test_manual_codex_simulation_proves_one_authenticated_e1_projection_only():
    result = run()
    database = Path(result["database"])
    assert result["label"] == SIMULATION_LABEL
    assert database != ACTIVE_CASE_DATABASE and database.exists()
    assert result["provider_called"] is False and result["outputs_dispatched"] is False
    assert result["liq"] == {"accepted": True}
    assert result["e1"]["observation_count"] == result["e1"]["projection_count"] == 1
    assert result["e1"]["e1_count"] == 1 and result["e1"]["job_status"] == "PENDING_CAPTURE"
    assert result["duplicate"] == {"deduped": True}
