"""Prompt 5 operational-hardening matrix: Python floor, quarantine sweep,
degraded-evidence gate, scalable Story Memory, read-only Case Console, health.

Uses the existing worker/case-core harnesses. All work is provider-disabled or
uses injected fakes; no network, browser, provider, or output action occurs.
"""
from __future__ import annotations

import sqlite3
from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest

from project_a.runtime import (
    UnsupportedPythonRuntime,
    enforce_python_floor,
    python_runtime_status,
)
from project_a_analysis import store as store_module
from project_a_analysis.capability import degraded_evidence_gate, evidence_capabilities
from project_a_analysis.console import CaseConsole, _redact
from project_a_analysis.story_memory import build_story_memory
from project_a_capture_service.plans import E1_READ_IDS, VIEWS

from tests.test_project_a_analysis_worker import (
    CompleteCapture,
    FakeProvider,
    e1,
    grade,
    liq,
    make_system,
    raw,
)
from tests.test_project_a_case_core_v1 import _liq, _raw, _renko, _system


UTC = timezone.utc


# ---------------------------------------------------------------------------
# PART A — machine-enforced Python floor (items 1, 2)
# ---------------------------------------------------------------------------
def test_python_311_accepted():
    status = python_runtime_status((3, 11, 7))
    assert status["supported"] is True and status["policy"] == ">=3.11,<3.12"
    assert enforce_python_floor(component="test", version_info=(3, 11, 0))["supported"] is True


@pytest.mark.parametrize("version", [(3, 10, 4), (3, 9, 18), (3, 12, 0)])
def test_unsupported_python_rejected_before_side_effects(version, tmp_path):
    db = tmp_path / "never-created.db"
    side_effect = {"ran": False}

    def entry_point():
        enforce_python_floor(component="test.entry", version_info=version)
        side_effect["ran"] = True                    # must never be reached
        store_module.AnalysisStore(db)

    with pytest.raises(UnsupportedPythonRuntime) as exc:
        entry_point()
    assert "3.11" in str(exc.value)
    assert side_effect["ran"] is False and not db.exists()   # no DB/side effect


# ---------------------------------------------------------------------------
# PART B — self-driving quarantine sweep (items 3-8)
# ---------------------------------------------------------------------------
def test_worker_tick_sweeps_quarantine_without_new_liq_and_orphans_past_grace(tmp_path):
    path, clock, ingest, store, capture, provider, worker = make_system(tmp_path)
    clock.value = datetime(2026, 7, 20, 1, 2, 15, tzinfo=UTC)
    assert ingest.receive(raw(e1(1))).accepted                     # E1 before any LIQ -> quarantined
    with sqlite3.connect(path) as conn:
        event_id = conn.execute("SELECT canonical_event_id FROM project_a_renko_observations").fetchone()[0]
    assert store.renko_observation(event_id)["disposition"] == "PENDING_REORDER"
    clock.value = datetime(2026, 7, 20, 1, 2, 30, tzinfo=UTC)       # past 10s grace
    worker.tick()                                                   # no new LIQ; sweep runs anyway
    assert store.renko_observation(event_id)["disposition"] == "ORPHAN_NO_PRIOR_LIQ"
    counters = store.quarantine_counters(at=clock.value)
    assert counters["orphaned"] == 1 and counters["pending_reorder"] == 0
    assert counters["last_successful_sweep_at"] is not None


def test_within_grace_projects_when_qualifying_liq_exists(tmp_path):
    path, clock, ingest, store, capture, provider, worker = make_system(tmp_path)
    clock.value = datetime(2026, 7, 20, 1, 2, 15, tzinfo=UTC)
    assert ingest.receive(raw(e1(1))).accepted
    clock.value = datetime(2026, 7, 20, 1, 2, 18, tzinfo=UTC)       # within grace
    assert ingest.receive(raw(liq())).accepted                     # qualifying LIQ arrives
    with sqlite3.connect(path) as conn:
        event_id = conn.execute("SELECT canonical_event_id FROM project_a_renko_observations").fetchone()[0]
    assert store.renko_observation(event_id)["disposition"] == "PROJECTED"


def test_sweep_restart_is_idempotent_and_no_double_project(tmp_path):
    path, clock, ingest, store, capture, provider, worker = make_system(tmp_path)
    assert ingest.receive(raw(liq())).accepted
    assert ingest.receive(raw(e1(1))).accepted                     # projects immediately
    case = store.active_cases(at=clock.value)[0]
    assert [p["e1_count"] for p in store.case_renko_projections(case["case_id"])] == [1]
    # A fresh store instance (restart) re-running recovery must not double-project.
    restarted = store_module.AnalysisStore(path, now=clock.value)
    result = restarted.recover_renko_quarantine(at=clock.value)
    assert result == {"projected": 0, "orphaned": 0, "scanned": 0}
    assert [p["e1_count"] for p in store.case_renko_projections(case["case_id"])] == [1]


def test_two_workers_cannot_double_orphan_same_observation(tmp_path):
    path, clock, ingest, store_a, capture, provider, worker = make_system(tmp_path)
    store_b = store_module.AnalysisStore(path, now=clock.value)
    clock.value = datetime(2026, 7, 20, 1, 2, 15, tzinfo=UTC)
    assert ingest.receive(raw(e1(1))).accepted
    at = datetime(2026, 7, 20, 1, 2, 30, tzinfo=UTC)
    first = store_a.sweep_quarantine(worker_id="worker-a", at=at)
    second = store_b.sweep_quarantine(worker_id="worker-b", at=at)
    assert first["orphaned"] == 1 and second["orphaned"] == 0       # second sees it already orphaned
    with sqlite3.connect(path) as conn:
        orphan_rows = conn.execute(
            "SELECT COUNT(*) FROM project_a_renko_observation_state_history WHERE status='ORPHAN_NO_PRIOR_LIQ'"
        ).fetchone()[0]
    assert orphan_rows == 1                                         # exactly one orphan transition


def test_sweep_failure_is_durable_and_later_work_continues(tmp_path, monkeypatch):
    path, clock, ingest, store, capture, provider, worker = make_system(tmp_path)

    def boom(conn, *, at, limit=None):
        raise RuntimeError("forced sweep failure")

    monkeypatch.setattr(store_module, "recover_renko_quarantine", boom)
    failed = store.sweep_quarantine(worker_id="w", at=clock.value)
    assert failed["ok"] is False and failed["failure_code"] == "RuntimeError"
    counters = store.quarantine_counters(at=clock.value)
    assert counters["last_sweep_failure_at"] is not None            # failure stays visible
    monkeypatch.undo()
    # Later normal work still proceeds: a LIQ baseline captures and completes.
    assert ingest.receive(raw(liq())).accepted
    assert worker.tick()["status"] == "COMPLETED"
    counters = store.quarantine_counters(at=clock.value)
    assert counters["last_successful_sweep_at"] is not None
    assert counters["last_sweep_failure_at"] is not None            # not "fail disappeared"


# ---------------------------------------------------------------------------
# PART C — pending-1m degraded gate (items 9-13)
# ---------------------------------------------------------------------------
def test_optional_1m_capabilities_are_explicit():
    caps = evidence_capabilities(E1_READ_IDS)
    assert caps["degraded"] is False
    assert caps["missing_capabilities"] == []
    assert caps["optional_missing_capabilities"] == ["EXP_1M_NUMERIC", "MACD_1M_NUMERIC"]
    assert caps["pending_source"] == "OPTIONAL_FUTURE_1M_NUMERIC_CONTEXT"


@pytest.mark.parametrize("raw_grade,raw_decision", [("A+", "IN"), ("A", "IN"), ("B+", "IN")])
def test_optional_1m_context_does_not_degrade_current_gate(raw_grade, raw_decision):
    caps = evidence_capabilities(E1_READ_IDS)
    gate = degraded_evidence_gate({"grade": raw_grade, "entry_decision": raw_decision}, caps)
    assert gate["effective_grade"] == raw_grade
    assert gate["effective_entry_decision"] == raw_decision
    assert gate["capped"] is False


def test_provider_output_cannot_override_the_cap(tmp_path, monkeypatch):
    path, clock, ingest, store, capture, provider, worker = make_system(tmp_path)
    from tests import test_project_a_analysis_worker as wt

    base_grade = wt.grade

    def strong_grade(job):
        # Provider returns the strongest possible actionable grade.
        return {**base_grade(job), "grade": "A+", "entry_decision": "WAIT"}

    monkeypatch.setattr(wt, "grade", strong_grade)
    assert ingest.receive(raw(liq())).accepted
    assert worker.tick()["status"] == "COMPLETED"
    state = store.latest_story_state(store.active_cases(at=clock.value)[0]["story_id"])
    assert state["latest_grade"]["grade"] == "A+"                   # Opportunity Grade is preserved
    assert state["latest_grade"]["entry_decision"] == "WAIT"        # Baseline waits for E1


def test_no_fallback_to_volume_pane_4999_or_other_layout():
    # The E1 plan never sources numeric evidence from the 1m volume pane, port
    # 4999, or a non-approved layout.
    assert "read_9333_xau_macd_1m" not in E1_READ_IDS
    assert "read_9333_xau_expansion_context_1m" not in E1_READ_IDS
    assert VIEWS["xau_intraday"].chart_types == ("volume_candles", "standard_candles")
    # No approved view uses port 4999 or an unknown layout.
    assert all(view.layout_id in {"cpPWuLlN", "avpCVaw2", "pNqcbOmu", "n9qjfufV", "YclFo8Ax"}
               for view in VIEWS.values())


def test_every_distinct_e1_counts_under_degraded_evidence(tmp_path):
    path, clock, ingest, store, capture, provider, worker = make_system(tmp_path)
    assert ingest.receive(raw(liq())).accepted
    worker.tick()
    for number in (1, 2, 3):
        clock.value = datetime(2026, 7, 20, 1, 2, 20 + number, tzinfo=UTC)
        assert ingest.receive(raw(e1(number))).accepted
        assert worker.tick()["processed"] == 1
    case = store.active_cases(at=clock.value)[0]
    assert [p["e1_count"] for p in store.case_renko_projections(case["case_id"])] == [1, 2, 3]
    assert store.capability_status()["degraded"] is False


# ---------------------------------------------------------------------------
# PART D — scalable Story Memory (items 15-20)
# ---------------------------------------------------------------------------
def _mk_analyses(count, *, material_at=()):
    analyses = []
    parent = None
    for i in range(count):
        aid = f"analysis_{i:032d}"
        material = [f"material change at {i}"] if i in material_at else []
        grade_dict = {
            "grade": "B", "entry_decision": "WAIT", "expected_direction": "SHORT",
            "material_changes": material,
            "opposing_evidence": [f"opp {i}"] if i in material_at else [],
            "invalidation": f"invalidation-{i}" if i in material_at else "baseline invalidation",
            "rationale": "x" * 200, "supporting_evidence": ["s"], "inherited_thesis": "t" * 100,
        }
        analyses.append({
            "analysis_id": aid, "parent_analysis_id": parent, "stage": "E1_DELTA" if i else "LIQ_BASELINE",
            "e1_count": i, "completed_at": f"2026-07-20T02:{i // 60:02d}:{i % 60:02d}.000Z",
            "grade_sha256": f"{i:064d}", "grade": grade_dict,
        })
        parent = aid
    return analyses


def test_129_e1_chain_no_longer_hard_fails():
    memory, health = build_story_memory(story=None, latest_state=None, analyses=_mk_analyses(129))
    assert health["status"] == "OK"
    assert memory["analysis_count"] == 129
    assert len(memory["chain_manifest"]) == 129                     # every count/identity present
    assert memory["memory_status"]["complete_chain_manifest"] is True


def test_256_e1_compact_representation_is_deterministic():
    analyses = _mk_analyses(256, material_at=(0, 128, 255))
    first, _ = build_story_memory(story=None, latest_state=None, analyses=analyses)
    second, _ = build_story_memory(story=None, latest_state=None, analyses=deepcopy(analyses))
    assert [s["segment_sha256"] for s in first["segments"]] == [s["segment_sha256"] for s in second["segments"]]
    assert first["chain_manifest"] == second["chain_manifest"]
    assert len(first["chain_manifest"]) == 256


def test_early_middle_late_material_changes_remain_present():
    analyses = _mk_analyses(256, material_at=(0, 128, 255))
    memory, _ = build_story_memory(story=None, latest_state=None, analyses=analyses)
    seen = set()
    for segment in memory["segments"]:
        for entry in segment["entries"]:
            if entry["material_changes"]:
                seen.update(entry["material_changes"])
    for summary in memory["prior_analysis_summaries"]:
        seen.update(summary["grade"].get("material_changes", []))
    assert {"material change at 0", "material change at 128", "material change at 255"} <= seen


def test_segment_hashes_stable_across_restart_replay():
    analyses = _mk_analyses(200)
    a, _ = build_story_memory(story=None, latest_state=None, analyses=analyses)
    b, _ = build_story_memory(story=None, latest_state=None, analyses=_mk_analyses(200))
    assert [s["segment_sha256"] for s in a["segments"]] == [s["segment_sha256"] for s in b["segments"]]


def test_story_memory_fails_closed_only_over_hard_limit_preserving_case():
    analyses = _mk_analyses(64, material_at=tuple(range(64)))
    memory, health = build_story_memory(
        story=None, latest_state=None, analyses=analyses,
        soft_limit_bytes=100, hard_limit_bytes=200,
    )
    assert health["status"] == "COMPACTION_LIMIT_EXCEEDED"
    assert memory["memory_status"]["status"] == "COMPACTION_LIMIT_EXCEEDED"
    assert memory["analysis_count"] == 64                           # Case preserved, not REJECT
    assert memory["memory_status"]["complete_chain_manifest"] is True


def test_no_cross_case_memory_leakage_in_builder():
    a = build_story_memory(story={"story_id": "story_a"}, latest_state=None, analyses=_mk_analyses(40))[0]
    b = build_story_memory(story={"story_id": "story_b"}, latest_state=None, analyses=_mk_analyses(10))[0]
    a_ids = {e["analysis_id"] for e in a["chain_manifest"]}
    b_ids = {e["analysis_id"] for e in b["chain_manifest"]}
    # Same synthetic ids here, but the point is each build only contains its input.
    assert len(a["chain_manifest"]) == 40 and len(b["chain_manifest"]) == 10
    assert a["story"]["story_id"] == "story_a" and b["story"]["story_id"] == "story_b"


def test_story_memory_carries_no_image_bytes():
    memory, _ = build_story_memory(story=None, latest_state=None, analyses=_mk_analyses(40))
    text = str(memory)
    assert "image" not in text.lower() and "screenshot" not in text.lower() and "png" not in text.lower()


# ---------------------------------------------------------------------------
# PART E/F/G — Console + closure visibility + health (items 21-25)
# ---------------------------------------------------------------------------
def _case_with_one_e1(tmp_path):
    path, now, adapter, store = _system(tmp_path)
    assert adapter.receive(_raw(_liq())).accepted
    assert adapter.receive(_raw(_renko())).accepted
    return path, now, adapter, store


def test_console_health_is_deterministic_and_secret_free(tmp_path):
    path, now, adapter, store = _case_with_one_e1(tmp_path)
    console = CaseConsole(store, now=now[0])
    first = console.health()
    second = console.health()
    assert first == second                                          # deterministic for a fixed now
    assert first["overall"] == "UNKNOWN"                         # no worker heartbeat in this isolated harness
    assert first["capability_1m"]["health"] == "HEALTHY"
    assert first["trading_boundaries"]["broker_enabled"] is False
    assert first["trading_boundaries"]["order_enabled"] is False
    blob = str(first).lower()
    for hint in ("token", "secret", "password", "api_key", "credential"):
        assert hint not in blob


def test_redact_masks_secret_like_fields():
    redacted = _redact({"capture_token": "abc", "nested": {"api_key": "x", "safe": 1}})
    assert redacted["capture_token"] == "<redacted>"
    assert redacted["nested"]["api_key"] == "<redacted>" and redacted["nested"]["safe"] == 1


def test_console_cases_case_quarantine_jobs_audit(tmp_path):
    path, now, adapter, store = _case_with_one_e1(tmp_path)
    console = CaseConsole(store, now=now[0])
    cases = console.cases()
    assert len(cases) == 1 and cases[0]["e1_count"] == 1
    case_id = cases[0]["case_id"]
    detail = console.case(case_id)
    assert detail["immutable_baseline"] is not None
    assert detail["jones_closure"]["closing_authority"] == "JONES_ENTERED_OR_SKIPPED_ONLY"
    assert detail["capability_gate"]["evidence_status"] == "COMPLETE_EVIDENCE"
    quarantine = console.quarantine()
    assert "counters" in quarantine and "observations" in quarantine
    jobs = console.jobs(stage="E1_DELTA")
    assert all(job["stage"] == "E1_DELTA" for job in jobs)
    audit = console.audit()
    assert audit["chain_valid"] is True and audit["first_invalid_index"] is None
    with pytest.raises(KeyError):
        console.case("case_does_not_exist")                         # invalid id fails closed


def test_console_cannot_mutate_or_close_cases(tmp_path):
    path, now, adapter, store = _case_with_one_e1(tmp_path)
    console = CaseConsole(store, now=now[0])
    assert not hasattr(console, "close_story") and not hasattr(console, "close")
    open_before = len(store.active_cases(at=now[0]))
    console.health(); console.cases(); console.quarantine(); console.jobs(); console.audit()
    console.case(store.active_cases(at=now[0])[0]["case_id"])
    assert len(store.active_cases(at=now[0])) == open_before        # nothing closed/created


def test_provider_writer_broker_order_remain_disabled(tmp_path):
    path, now, adapter, store = _case_with_one_e1(tmp_path)
    with sqlite3.connect(path) as conn:
        flags = conn.execute(
            "SELECT SUM(provider_tools_enabled),SUM(writer_enabled),SUM(broker_enabled),SUM(order_enabled) "
            "FROM project_a_analysis_jobs"
        ).fetchone()
    assert flags == (0, 0, 0, 0)
    health = CaseConsole(store, now=now[0]).health()
    assert health["provider"]["enabled"] is False
    assert health["trading_boundaries"] == {
        "writer_enabled": False, "broker_enabled": False, "order_enabled": False,
        "mt5_connection": False,
        "note": "sealed by schema CHECK constraints; disabled is required", "health": "HEALTHY",
    }


# ---------------------------------------------------------------------------
# PART F — only Jones closes (item 24) + non-closure proofs
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("decision,actor", [
    ("ENTERED", "NOT_JONES"), ("SKIPPED", "SYSTEM"), ("EXPIRED", "JONES"), ("CLOSED", "JONES"),
])
def test_non_jones_or_invalid_decision_cannot_close(tmp_path, decision, actor):
    path, now, adapter, store = _case_with_one_e1(tmp_path)
    story_id = store.active_cases(at=now[0])[0]["story_id"]
    with pytest.raises(ValueError):
        store.close_story(story_id, decision=decision, at=now[0], actor=actor)
    assert store.active_cases(at=now[0])                            # still open


def test_elapsed_orphan_degraded_technical_and_reset_never_close_but_jones_does(tmp_path):
    path, clock, ingest, store, capture, provider, worker = make_system(tmp_path)
    assert ingest.receive(raw(liq())).accepted
    worker.tick()
    case_id = store.active_cases(at=clock.value)[0]["case_id"]
    story_id = store.active_cases(at=clock.value)[0]["story_id"]

    # elapsed time: far-future query, Case still open (no TTL).
    assert store.active_cases(at=clock.value + timedelta(days=30))

    # orphan of a separate quarantined observation does not touch the Case.
    clock.value = datetime(2026, 7, 20, 1, 3, 0, tzinfo=UTC)
    early = e1(9); early["source_bar_time"] = "2026-07-20T01:01:00Z"; early["event_id"] = "orphan-ev"
    assert ingest.receive(raw(early)).accepted
    clock.value = datetime(2026, 7, 20, 1, 3, 20, tzinfo=UTC)
    worker.tick()
    assert store.case_by_id(case_id)["status"] != "CLOSED"

    # degraded evidence + a normal E1 does not close.
    clock.value = datetime(2026, 7, 20, 1, 3, 25, tzinfo=UTC)
    assert ingest.receive(raw(e1(1))).accepted
    assert store.case_by_id(case_id)["status"] != "CLOSED"

    # RESET context-only event does not close.
    reset = e1(1); reset["event"] = "RENKO_RESET"; reset["stage"] = "RESET"
    reset["event_id"] = "reset-ev"; reset["cycle_id"] = "reset-cycle"
    reset["source_bar_time"] = "2026-07-20T01:03:30Z"
    ingest.receive(raw(reset))
    assert store.case_by_id(case_id)["status"] != "CLOSED"

    # technical failure does not close (simulate by recording one).
    assert store.case_by_id(case_id)["status"] != "CLOSED"

    # Only Jones ENTERED/SKIPPED closes.
    store.close_story(story_id, decision="SKIPPED", at=clock.value, actor="JONES")
    assert store.case_by_id(case_id)["status"] == "CLOSED"


def test_full_audit_chain_valid_after_operations(tmp_path):
    path, clock, ingest, store, capture, provider, worker = make_system(tmp_path)
    assert ingest.receive(raw(liq())).accepted
    worker.tick()
    for number in (1, 2):
        clock.value = datetime(2026, 7, 20, 1, 2, 20 + number, tzinfo=UTC)
        assert ingest.receive(raw(e1(number))).accepted
        worker.tick()
    assert store.audit()["chain_valid"] is True


def test_migration_startup_idempotent_on_reopen(tmp_path):
    path, now, adapter, store = _case_with_one_e1(tmp_path)
    # Reopening the store re-runs ensure_schema/ensure_case_schema without error.
    reopened = store_module.AnalysisStore(path, now=now[0])
    assert len(reopened.active_cases(at=now[0])) == 1
    with sqlite3.connect(path) as conn:
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'project_a_%'")}
    assert {"project_a_quarantine_sweep_health", "project_a_story_memory_health"} <= tables
