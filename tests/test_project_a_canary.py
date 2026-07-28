"""CONTROLLED_CANARY tooling tests — deterministic, isolated, no 9333/network.

These prove the canary's isolation guards and that the in-process slice
(real ingress adapter -> Case -> job -> capture -> deterministic reviewer ->
Story) behaves correctly, using a fake capture. The real read-only 9333 MCP
capture is exercised only by the out-of-band canary run, never in CI.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from capture.base import ROOT
from project_a_analysis.store import AnalysisStore
from project_a_analysis.worker import AnalysisWorker
from project_a_canary import CANARY_LABELS
from project_a_canary.events import liq_touch_event, renko_e1_event
from project_a_canary.reviewer import DeterministicCanaryReviewer
from project_a_canary.runner import (
    CanaryIsolationError,
    CanaryPaths,
    CanaryRunner,
    FORBIDDEN_PORTS,
    assert_path_isolated,
    assert_port_allowed,
    free_loopback_port,
    new_token,
)

from tests.test_project_a_analysis_worker import CompleteCapture, Clock, adapter as make_adapter, raw

UTC = timezone.utc
FIXED = datetime(2026, 7, 20, 1, 2, 0, tzinfo=UTC)


# ---------------------------------------------------------------------------
# Isolation guards (Part A / Part J)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("port", sorted(FORBIDDEN_PORTS))
def test_forbidden_ports_are_rejected(port):
    with pytest.raises(CanaryIsolationError):
        assert_port_allowed(port)


def test_free_loopback_port_is_allowed():
    port = free_loopback_port()
    assert 1024 <= port <= 65535 and port not in FORBIDDEN_PORTS
    assert assert_port_allowed(port) == port


@pytest.mark.parametrize("live", [
    "storage/project_a_case.db", "storage/project_a.db", "storage/project_a_capture_service.db", "storage/trading.db",
    "storage/project_a_capture_evidence", "storage/project_a_canary.db",
])
def test_live_storage_paths_are_refused(live):
    with pytest.raises(CanaryIsolationError):
        assert_path_isolated(ROOT / live)


def test_temp_canary_path_is_isolated(tmp_path):
    assert assert_path_isolated(tmp_path / "x.db") == (tmp_path / "x.db").resolve()


def test_token_is_in_memory_and_never_in_evidence(tmp_path):
    token = new_token()
    assert 32 <= len(token.encode()) <= 256
    paths = CanaryPaths.create("run-token", temp_root=tmp_path)
    runner = CanaryRunner(paths=paths, token=token)
    runner.write_evidence_index({"note": "no token here"})
    index_text = paths.evidence_index.read_text(encoding="utf-8")
    assert token not in index_text
    assert all(label in index_text for label in CANARY_LABELS)  # labels on every index


def test_canary_paths_are_all_outside_live_storage(tmp_path):
    paths = CanaryPaths.create("run-paths", temp_root=tmp_path)
    for p in (paths.canary_db, paths.capture_db, paths.capture_artifacts, paths.mcp_evidence):
        assert assert_path_isolated(p)  # does not raise


def test_synthetic_canary_unavailable_in_normal_runtime():
    # The production entry points must not import the canary package, and the
    # canary ingress route must not exist in the production webhook source.
    for module in ("ingest/webhook_server.py", "project_a_analysis/worker.py",
                   "project_a_capture_service/service.py", "project_a_capture_service/cli.py"):
        src = (ROOT / module).read_text(encoding="utf-8")
        assert "project_a_canary" not in src
        assert "/canary/" not in src


def test_partial_startup_failure_tears_down_started_children(tmp_path, monkeypatch):
    paths = CanaryPaths.create("run-partial", temp_root=tmp_path)
    runner = CanaryRunner(paths=paths, token=new_token())

    class FakeProc:
        def __init__(self): self.pid = 4242; self.returncode = None; self._killed = False
        def terminate(self): self._killed = True
        def wait(self, timeout=None): self.returncode = 0; return 0
        def kill(self): self._killed = True

    started = FakeProc()
    monkeypatch.setattr(runner, "children", [
        type("C", (), {"name": "capture_service", "port": free_loopback_port(),
                       "pid": started.pid, "process": started})()
    ])
    receipt = runner.teardown()
    assert started._killed is True
    assert receipt["stopped"][0]["pid"] == 4242
    assert receipt["canary_labels"] == list(CANARY_LABELS)


# ---------------------------------------------------------------------------
# Deterministic reviewer (Part E)
# ---------------------------------------------------------------------------
def test_run_verdict_helper_detects_failed_capture_tick():
    from project_a_canary.run import classify_tick
    assert classify_tick({"status": "COMPLETED", "processed": 1}) is None
    assert classify_tick(
        {"ok": False, "status": "PENDING_CAPTURE", "failure_code": "CAPTURE_INTEGRITY_FAILURE"}
    ) == "CANARY_CAPTURE_BLOCKED"
    assert classify_tick({"ok": True, "status": None, "processed": 0}) == "CANARY_PIPELINE_BLOCKED"


def test_reviewer_is_deterministic_non_actionable_and_no_network():
    reviewer = DeterministicCanaryReviewer()
    job = {"story_id": "story_" + "a" * 32, "analysis_id": "analysis_" + "b" * 32,
           "parent_analysis_id": None, "stage": "LIQ_BASELINE", "e1_count": 0}
    resp = reviewer.invoke(job=job, evidence=None, client_request_id="c", idempotency_key="k")
    assert reviewer.network_calls == 0
    assert resp.provider_request_id == "CANARY_DETERMINISTIC_NO_NETWORK"
    assert resp.grade["grade"] == "A" and resp.grade["entry_decision"] == "WAIT"


# ---------------------------------------------------------------------------
# Full in-process slice with fake capture (Parts C/E/F retry idempotency)
# ---------------------------------------------------------------------------
def _slice(tmp_path):
    path = tmp_path / "project_a_canary.db"
    clock = Clock(datetime(2026, 7, 20, 1, 2, 5, tzinfo=UTC))
    ingest = make_adapter(path, clock)
    store = AnalysisStore(path, now=clock())
    capture = CompleteCapture(tmp_path / "evidence")
    reviewer = DeterministicCanaryReviewer()
    worker = AnalysisWorker(store=store, capture=capture, provider=reviewer,
                            worker_id="canary-worker", clock=clock)
    return path, clock, ingest, store, reviewer, worker


def test_slice_liq_creates_case_and_preserves_grade_but_waits_for_e1(tmp_path):
    path, clock, ingest, store, reviewer, worker = _slice(tmp_path)
    assert ingest.receive(raw(liq_touch_event(run_id="t", now=FIXED))).accepted
    cases = store.active_cases(at=clock.value)
    assert len(cases) == 1
    assert worker.tick()["status"] == "COMPLETED"
    state = store.latest_story_state(cases[0]["story_id"])
    # Baseline preserves its A Opportunity Grade but cannot enter before E1.
    assert state["latest_grade"]["grade"] == "A"
    assert state["latest_grade"]["entry_decision"] == "WAIT"
    caps = store.capability_status()
    assert caps["degraded"] is False
    assert caps["missing_capabilities"] == []
    assert caps["optional_missing_capabilities"] == ["EXP_1M_NUMERIC", "MACD_1M_NUMERIC"]
    assert reviewer.network_calls == 0


def test_slice_liq_retry_is_idempotent_no_duplicate_case(tmp_path):
    path, clock, ingest, store, reviewer, worker = _slice(tmp_path)
    liq = liq_touch_event(run_id="t", now=FIXED)
    assert ingest.receive(raw(liq)).accepted
    assert ingest.receive(raw(liq)).deduped is True
    assert len(store.active_cases(at=clock.value)) == 1  # no duplicate Case


def test_slice_e1_projects_increments_and_replay_is_idempotent(tmp_path):
    path, clock, ingest, store, reviewer, worker = _slice(tmp_path)
    assert ingest.receive(raw(liq_touch_event(run_id="t", now=FIXED))).accepted
    worker.tick()  # baseline
    case = store.active_cases(at=clock.value)[0]
    e1 = renko_e1_event(run_id="t", now=datetime(2026, 7, 20, 1, 2, 15, tzinfo=UTC))
    assert ingest.receive(raw(e1)).accepted
    assert [p["e1_count"] for p in store.case_renko_projections(case["case_id"])] == [1]
    assert worker.tick()["processed"] == 1
    # Replay the exact same E1 -> no second projection / count / job.
    assert ingest.receive(raw(e1)).deduped is True
    assert [p["e1_count"] for p in store.case_renko_projections(case["case_id"])] == [1]
    e1_jobs = [j for j in store.inspect_jobs() if j["stage"] == "E1_DELTA"]
    assert len(e1_jobs) == 1


def test_slice_worker_restart_is_idempotent(tmp_path):
    path, clock, ingest, store, reviewer, worker = _slice(tmp_path)
    assert ingest.receive(raw(liq_touch_event(run_id="t", now=FIXED))).accepted
    worker.tick()
    results_before = len([j for j in store.inspect_jobs() if j["status"] == "COMPLETED"])
    # "Restart": a fresh worker instance against the same canary DB.
    restarted = AnalysisWorker(store=AnalysisStore(path, now=clock.value),
                               capture=CompleteCapture(tmp_path / "evidence2"),
                               provider=DeterministicCanaryReviewer(), worker_id="canary-worker-2",
                               clock=clock)
    restarted.tick()
    assert len([j for j in store.inspect_jobs() if j["status"] == "COMPLETED"]) == results_before
    assert store.audit()["chain_valid"] is True
    assert len(store.active_cases(at=clock.value)) == 1  # no duplicate Case
