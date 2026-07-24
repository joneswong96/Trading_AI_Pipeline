from __future__ import annotations

import json
import sqlite3
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import pytest

from ingest.project_a.config import ProjectAConfig
from ingest.project_a.raw_producer_adapter import ProjectARawProducerAdapter
from project_a_analysis.case_schema import ensure_case_schema
from project_a_analysis.store import AnalysisStore, enqueue_analysis_trigger


FIXTURE = Path(__file__).parents[1] / "fixtures" / "project_a" / "section2_producer_events_v1.json"
COMPAT_FIXTURE = Path(__file__).parents[1] / "fixtures" / "project_a" / "analysis_compatibility_events_v1.json"


def _liq() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["events"][0]


def _raw(event: dict, *, pretty: bool = False) -> bytes:
    return json.dumps(event, indent=2 if pretty else None, separators=None if pretty else (",", ":")).encode()


def _system(tmp_path, now: datetime | None = None):
    value = [now or datetime(2026, 7, 20, 1, 2, 5, tzinfo=timezone.utc)]
    path = tmp_path / "case-core.db"
    adapter = ProjectARawProducerAdapter(ProjectAConfig(database_path=path), clock=lambda: value[0])
    return path, value, adapter, AnalysisStore(path, now=value[0])


def _retouch(event: dict, *, touch=2, source="2026-07-20T01:07:00Z") -> dict:
    value = deepcopy(event)
    value.update(event_id=f"fixture-liq-retouch-{touch}-{source[14:19].replace(':', '')}",
                 source_bar_time=source, touch_count=touch, market_price="3400.75")
    return value


def _renko(*, stage="E1", event_id="fixture-renko-e1-1", source="2026-07-20T01:02:15Z") -> dict:
    events = json.loads(COMPAT_FIXTURE.read_text(encoding="utf-8"))["events"]
    event = deepcopy(next((item for item in events if item.get("event") == f"RENKO_{stage}"), events[1]))
    event.update(event_id=event_id, event=f"RENKO_{stage}", stage=stage, source_bar_time=source)
    if stage == "RESET":
        event.update(direction="NONE", signal_price=None)
    return event


@pytest.mark.parametrize("field,value", [
    ("producer_id", "EXP_V3"), ("producer_revision", "8"), ("symbol", "USTEC"),
    ("feed", "OTHER"), ("anchor_timeframe", "1m"),
])
def test_direct_store_rejects_every_non_authoritative_case_creator(field, value):
    event = _liq()
    event["canonical_event_id"] = "evt1_" + "a" * 64
    event[field] = value
    result = enqueue_analysis_trigger(
        object(), canonical_event=event, recorded_at=datetime(2026, 7, 20, tzinfo=timezone.utc),
    )
    assert result == {"queued": False, "reason": "CASE_CREATION_NOT_AUTHORIZED"}


def test_initial_case_has_one_deterministic_case_baseline_job_and_mapping(tmp_path):
    path, now, adapter, store = _system(tmp_path)
    first = _liq()
    assert adapter.receive(_raw(first)).research_wake is True
    cases = store.active_cases(at=now[0])
    assert len(cases) == 1
    case = cases[0]
    assert case["generation"] == 1 and case["status"] == "BASELINE_PENDING"
    assert len(store.inspect_jobs("PENDING_CAPTURE")) == 1
    baseline = store.immutable_baseline(case["case_id"])
    assert baseline["initial_canonical_event_id"] and baseline["baseline_job_id"]
    assert store.story_mapping(case["case_id"])["story_id"] == case["story_id"]
    assert adapter.receive(_raw(first, pretty=True)).deduped is True
    assert store.case_by_id(case["case_id"])["case_id"] == case["case_id"]
    assert len(store.inspect_jobs("PENDING_CAPTURE")) == 1


def test_semantic_duplicate_retouch_and_immutable_baseline(tmp_path):
    path, now, adapter, store = _system(tmp_path)
    first = _liq()
    adapter.receive(_raw(first))
    case = store.active_cases(at=now[0])[0]
    before = store.immutable_baseline(case["case_id"])
    now[0] = datetime(2026, 7, 20, 1, 7, 5, tzinfo=timezone.utc)
    assert adapter.receive(_raw(_retouch(first))).research_wake is False
    after = store.case_by_id(case["case_id"])
    assert after["case_version"] == 2
    assert len(store.case_event_history(case["case_id"])) == 2
    assert store.immutable_baseline(case["case_id"]) == before
    assert len(store.inspect_jobs("PENDING_CAPTURE")) == 1
    with sqlite3.connect(path) as conn:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE project_a_case_baselines SET baseline_job_id='replacement' WHERE case_id=?", (case["case_id"],))
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM project_a_case_baselines WHERE case_id=?", (case["case_id"],))


def test_non_monotonic_and_conflicting_retouches_fail_closed(tmp_path):
    path, now, adapter, store = _system(tmp_path)
    first = _liq()
    assert adapter.receive(_raw(first)).accepted
    now[0] = datetime(2026, 7, 20, 1, 7, 5, tzinfo=timezone.utc)
    lower = _retouch(first, touch=1)
    assert adapter.receive(_raw(lower)).http_status == 409
    conflict = {**first, "event_id": "same-touch-conflict", "market_price": "3400.80"}
    assert adapter.receive(_raw(conflict)).http_status == 409
    case = store.active_cases(at=now[0])[0]
    assert case["case_version"] == 1
    assert len(store.case_event_history(case["case_id"])) == 1
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM project_a_producer_receipts WHERE status='CONFLICT'").fetchone()[0] == 2


def test_different_levels_are_concurrent_and_old_retouch_keeps_the_same_case_until_jones_closes(tmp_path):
    path, now, adapter, store = _system(tmp_path)
    first = _liq()
    other = deepcopy(first)
    other.update(event_id="fixture-liq-other-level", source_bar_time="2026-07-20T01:03:00Z")
    other["source_creation_identity"] = {**other["source_creation_identity"], "source_sequence": 18}
    other["created_at_source"] = "2026-07-20T00:31:00Z"
    assert adapter.receive(_raw(first)).accepted
    first_case = store.active_cases(at=now[0])[0]
    now[0] = datetime(2026, 7, 20, 1, 3, 5, tzinfo=timezone.utc)
    assert adapter.receive(_raw(other)).accepted
    active = store.active_cases(at=now[0])
    assert len(active) == 2 and len({case["level_id"] for case in active}) == 2
    now[0] = datetime(2026, 7, 20, 2, 4, 5, tzinfo=timezone.utc)
    next_generation = _retouch(first, touch=2, source="2026-07-20T02:03:00Z")
    assert adapter.receive(_raw(next_generation)).accepted
    levels = store.cases_by_level(first_case["level_id"], first_case["level_version"])
    assert [case["generation"] for case in levels] == [1]
    assert levels[0]["case_version"] == 2
    assert len(store.active_cases(at=now[0])) == 2
    store.close_story(first_case["story_id"], decision="SKIPPED", at=now[0])
    later = _retouch(first, touch=3, source="2026-07-20T02:04:00Z")
    assert adapter.receive(_raw(later)).accepted
    assert [case["generation"] for case in store.cases_by_level(first_case["level_id"], first_case["level_version"])] == [1, 2]


def test_case_schema_migration_is_repeatable_rolls_back_and_rejects_unmanaged_legacy(tmp_path):
    path, now, adapter, store = _system(tmp_path)
    with sqlite3.connect(path) as conn:
        first = conn.execute("SELECT version,checksum FROM project_a_case_schema_meta").fetchall()
        ensure_case_schema(conn, "2026-07-20T01:02:05.000Z")
        assert conn.execute("SELECT version,checksum FROM project_a_case_schema_meta").fetchall() == first
    failed = tmp_path / "failed.db"
    with sqlite3.connect(failed) as conn:
        with pytest.raises(sqlite3.OperationalError):
            ensure_case_schema(conn, "2026-07-20T01:02:05.000Z", sql="CREATE TABLE broken(")
        assert conn.execute("SELECT name FROM sqlite_master WHERE name='project_a_case_schema_meta'").fetchone() is None
    legacy = tmp_path / "legacy.db"
    with sqlite3.connect(legacy) as conn:
        conn.execute("CREATE TABLE project_a_cases(case_id TEXT PRIMARY KEY)")
        conn.execute("INSERT INTO project_a_cases VALUES ('old')")
        with pytest.raises(RuntimeError, match="unmanaged legacy Case tables"):
            ensure_case_schema(conn, "2026-07-20T01:02:05.000Z")
        assert conn.execute("SELECT COUNT(*) FROM project_a_cases").fetchone()[0] == 1


def test_renko_never_creates_case_or_side_effect(tmp_path):
    path, now, adapter, store = _system(tmp_path)
    renko = json.loads(COMPAT_FIXTURE.read_text(encoding="utf-8"))["events"][1]
    result = adapter.receive(_raw(renko))
    assert result.accepted and result.research_wake is False
    assert store.active_cases(at=now[0]) == []
    assert store.inspect_jobs() == []


def test_e1_projects_to_every_preexisting_open_case_and_queues_one_incremental_review(tmp_path):
    path, now, adapter, store = _system(tmp_path)
    first = _liq()
    other = deepcopy(first)
    other.update(event_id="fixture-liq-other-pre-e1", source_bar_time="2026-07-20T01:02:01Z")
    other["source_creation_identity"] = {**other["source_creation_identity"], "source_sequence": 18}
    assert adapter.receive(_raw(first)).accepted
    assert adapter.receive(_raw(other)).accepted
    result = adapter.receive(_raw(_renko()))
    assert result.accepted and result.research_wake is False
    cases = store.active_cases(at=now[0])
    assert len(cases) == 2
    assert len(store.inspect_jobs("PENDING_CAPTURE")) == 4  # two baselines + two E1 deltas
    for case in cases:
        projections = store.case_renko_projections(case["case_id"])
        assert len(projections) == 1
        assert projections[0]["disposition"] == "E1_REVIEW_QUEUED"
        assert projections[0]["e1_count"] == 1
        assert store.case_by_id(case["case_id"])["case_version"] == 2


def test_distinct_e1_events_increment_but_same_event_retry_does_not(tmp_path):
    path, now, adapter, store = _system(tmp_path)
    assert adapter.receive(_raw(_liq())).accepted
    one = _renko()
    assert adapter.receive(_raw(one)).accepted
    assert adapter.receive(_raw(one, pretty=True)).deduped is True
    two = _renko(event_id="fixture-renko-e1-2", source="2026-07-20T01:02:20Z")
    assert adapter.receive(_raw(two)).accepted
    case = store.active_cases(at=now[0])[0]
    assert [row["e1_count"] for row in store.case_renko_projections(case["case_id"])] == [1, 2]
    assert len(store.inspect_jobs("PENDING_CAPTURE")) == 3


@pytest.mark.parametrize("stage", ["E2", "MAIN", "FIRE", "RESET"])
def test_non_e1_renko_is_durable_context_only(stage, tmp_path):
    path, now, adapter, store = _system(tmp_path)
    assert adapter.receive(_raw(_liq())).accepted
    case = store.active_cases(at=now[0])[0]
    result = adapter.receive(_raw(_renko(stage=stage, event_id=f"fixture-renko-{stage.lower()}-context")))
    assert result.accepted
    projection = store.case_renko_projections(case["case_id"])[0]
    assert projection["disposition"] == "CONTEXT_ONLY"
    assert projection["review_job_id"] is None
    assert store.case_by_id(case["case_id"])["case_version"] == 1
    assert len(store.inspect_jobs("PENDING_CAPTURE")) == 1


def test_reorder_grace_recovers_late_arriving_prior_liq_or_orphans_after_ten_seconds(tmp_path):
    path, now, adapter, store = _system(tmp_path)
    early = _renko(source="2026-07-20T01:02:15Z")
    assert adapter.receive(_raw(early)).accepted
    with sqlite3.connect(path) as conn:
        event_id = conn.execute("SELECT canonical_event_id FROM project_a_renko_observations").fetchone()[0]
    assert store.renko_observation(event_id)["disposition"] == "PENDING_REORDER"
    now[0] = datetime(2026, 7, 20, 1, 2, 10, tzinfo=timezone.utc)
    assert adapter.receive(_raw(_liq())).accepted
    assert store.renko_observation(event_id)["disposition"] == "PROJECTED"

    orphan_dir = tmp_path / "orphan"
    orphan_dir.mkdir()
    orphan_path, orphan_now, orphan_adapter, orphan_store = _system(orphan_dir)
    assert orphan_adapter.receive(_raw(_renko(event_id="fixture-renko-orphan"))).accepted
    orphan_now[0] = datetime(2026, 7, 20, 1, 2, 16, tzinfo=timezone.utc)
    restarted = AnalysisStore(orphan_path, now=orphan_now[0])
    assert restarted.recover_renko_quarantine(at=orphan_now[0])["orphaned"] == 1
    with sqlite3.connect(orphan_path) as conn:
        orphan_event = conn.execute("SELECT canonical_event_id FROM project_a_renko_observations").fetchone()[0]
    assert restarted.renko_observation(orphan_event)["disposition"] == "ORPHAN_NO_PRIOR_LIQ"
