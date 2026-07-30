from __future__ import annotations

import asyncio
import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

from project_a.product_contract import trajectory_template, validate_analysis_result
from project_a_analysis.console import main as console_main
from project_a_analysis.store import AnalysisStore
from project_a_analysis.worker import build_capture_arguments
from project_a_capture_service.schemas import CAPTURE_PLAN_VERSION
from project_a_ingress import CASE_INGRESS_PATH, CaseIngressIsolationError, create_case_ingress


ROOT = Path(__file__).parents[1]
LIQ = json.loads((ROOT / "fixtures/project_a/section2_producer_events_v1.json").read_text())["events"][0]
E1 = next(event for event in json.loads(
    (ROOT / "fixtures/project_a/analysis_compatibility_events_v1.json").read_text()
)["events"] if event["event"] == "RENKO_E1")
OUTCOMES = json.loads((ROOT / "fixtures/project_a/case_ingress_recorded_slice_v1.json").read_text())
TOKEN = "recorded-fixture-authentication-only"


class Clock:
    def __init__(self):
        self.value = datetime(2026, 7, 20, 1, 2, 5, tzinfo=timezone.utc)

    def __call__(self):
        return self.value


def _body(event: dict, *, pretty: bool = False) -> bytes:
    return json.dumps(event, indent=2 if pretty else None,
                      separators=None if pretty else (",", ":")).encode("utf-8")


def _post(app, body: bytes, *, token: str = TOKEN) -> httpx.Response:
    async def send():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://case-ingress.invalid",
        ) as client:
            return await client.post(CASE_INGRESS_PATH, content=body,
                                     headers={"Authorization": "Bearer " + token})
    return asyncio.run(send())


def _recorded_result(job: dict, *, baseline: bool) -> dict:
    outcome = OUTCOMES["baseline_outcome"] if baseline else OUTCOMES["e1_outcome"]
    return {
        "stage": job["stage"], "grade": outcome.get("grade", "B"),
        "expected_direction": "SHORT", "setup_hypothesis": "REJECTION",
        "entry_gate": outcome["entry_gate"],
        "entry_decision": outcome.get("entry_decision", "WAIT"),
        "analysis_status": "COMPLETE", "evidence_freshness": "FRESH",
        "what_changed": outcome.get("what_changed", []),
        "trajectory": trajectory_template(),
    }


def _enabled(tmp_path, clock: Clock):
    path = tmp_path / "recorded-case-ingress.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path, create_case_ingress(enabled=True, database_path=path, bearer_token=TOKEN, clock=clock)


def test_default_ingress_is_inactive_and_initialises_no_database(tmp_path):
    candidate = tmp_path / "must-not-exist.db"
    app = create_case_ingress()
    response = _post(app, _body(LIQ))
    assert response.status_code == 503
    assert response.json() == {"ok": False, "error_code": "CASE_INGRESS_DISABLED"}
    assert not candidate.exists()


def test_enabled_ingress_refuses_live_case_database():
    with pytest.raises(CaseIngressIsolationError):
        create_case_ingress(enabled=True, database_path=ROOT / "storage/project_a_case.db", bearer_token=TOKEN)


def test_authenticated_recorded_liq_e1_slice_is_case_only_idempotent_and_console_readable(tmp_path, capsys):
    clock = Clock()
    path, app = _enabled(tmp_path, clock)
    pre_liq_path, pre_liq_app = _enabled(tmp_path / "pre-liq", clock)
    pre = _post(pre_liq_app, _body(E1))
    assert pre.status_code == 200 and pre.json()["accepted"] is True
    pre_store = AnalysisStore(pre_liq_path, now=clock())
    assert pre_store.active_cases(at=clock()) == [] and pre_store.inspect_jobs() == []

    first = _post(app, _body(LIQ))
    assert first.status_code == 200 and first.json()["accepted"] is True and first.json()["wake"] is True
    assert _post(app, _body(LIQ, pretty=True)).json()["deduped"] is True

    store = AnalysisStore(path, now=clock())
    cases = store.active_cases(at=clock())
    assert len(cases) == 1
    case = cases[0]
    baseline = store.inspect_jobs("PENDING_CAPTURE")
    assert len(baseline) == 1 and baseline[0]["stage"] == "LIQ_BASELINE"
    assert build_capture_arguments(baseline[0])["required_capture_plan_version"] == CAPTURE_PLAN_VERSION
    validate_analysis_result(_recorded_result(baseline[0], baseline=True))

    clock.value = datetime(2026, 7, 20, 1, 2, 20, tzinfo=timezone.utc)
    e1 = deepcopy(E1)
    e1.update(event_id="recorded-case-e1-1", cycle_id="recorded-case-cycle-1",
              source_bar_time="2026-07-20T01:02:15Z")
    assert _post(app, _body(e1)).json()["accepted"] is True
    assert _post(app, _body(e1, pretty=True)).json()["deduped"] is True
    projections = store.case_renko_projections(case["case_id"])
    assert len(projections) == 1 and projections[0]["e1_count"] == 1
    jobs = store.inspect_jobs("PENDING_CAPTURE")
    delta = next(job for job in jobs if job["stage"] == "E1_DELTA")
    assert delta["story_id"] == case["story_id"] and delta["capture_scope"] == "BOUNDED_DELTA"
    validate_analysis_result(_recorded_result(delta, baseline=False))

    restarted = create_case_ingress(enabled=True, database_path=path, bearer_token=TOKEN, clock=clock)
    assert _post(restarted, _body(LIQ)).json()["deduped"] is True
    assert _post(restarted, _body(e1)).json()["deduped"] is True
    assert len(store.active_cases(at=clock())) == 1
    assert len(store.case_renko_projections(case["case_id"])) == 1
    assert len(store.inspect_jobs("PENDING_CAPTURE")) == 2
    assert store.provider_attempts(baseline[0]["job_id"]) == []
    with store.database.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM project_a_outbox").fetchone()[0] == 0

    assert console_main(["--db", str(path), "case", "--case-id", case["case_id"]]) == 0
    rendered = json.loads(capsys.readouterr().out)
    assert rendered["immutable_baseline"]["case_id"] == case["case_id"]
    assert rendered["renko_projections"][0]["e1_count"] == 1


@pytest.mark.parametrize("mutator", [
    lambda event: event.update(producer_id="EXP_V3"),
    lambda event: event.update(symbol="USTEC"),
    lambda event: event.update(schema="project_a.unknown/1.0"),
])
def test_wrong_producer_symbol_or_schema_fails_closed(mutator, tmp_path):
    clock = Clock()
    path, app = _enabled(tmp_path, clock)
    candidate = deepcopy(LIQ)
    mutator(candidate)
    response = _post(app, _body(candidate))
    assert response.status_code == 422
    assert AnalysisStore(path, now=clock()).active_cases(at=clock()) == []


def test_authentication_and_invalid_renko_sequence_fail_closed(tmp_path):
    clock = Clock()
    path, app = _enabled(tmp_path, clock)
    denied = _post(app, _body(LIQ), token="wrong-recorded-test-value")
    assert denied.status_code == 401
    store = AnalysisStore(path, now=clock())
    assert store.active_cases(at=clock()) == []

    invalid = deepcopy(E1)
    invalid.update(event_id="bad-sequence", event_sequence=0)
    rejected = _post(app, _body(invalid))
    assert rejected.status_code == 422
    assert store.active_cases(at=clock()) == [] and store.inspect_jobs() == []
