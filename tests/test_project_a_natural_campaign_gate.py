from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

from ingest.project_a.config import ProjectAConfig
from ingest.project_a.raw_producer_adapter import ProjectARawProducerAdapter
from project_a.campaign_gate import A_NATURAL_01, A_NATURAL_02, arm, rollback, snapshot
from ingest.project_a.database import ProjectADatabase
from project_a_ingress import campaign as campaign_controls


FIXTURE = Path(__file__).parents[1] / "fixtures/project_a/section2_producer_events_v1.json"
EVENT = json.loads(FIXTURE.read_text())['events'][0]


def raw(event: dict) -> bytes:
    return json.dumps(event, separators=(",", ":")).encode()


def adapter(path: Path) -> ProjectARawProducerAdapter:
    return ProjectARawProducerAdapter(
        ProjectAConfig(database_path=path),
        clock=lambda: datetime(2026, 7, 20, 1, 2, 5, tzinfo=timezone.utc),
        natural_ingress=True,
    )


def arm_one(path: Path) -> None:
    adapter(path)
    with ProjectADatabase(path).transaction(immediate=True) as conn:
        arm(conn)


def count(path: Path, table: str) -> int:
    with ProjectADatabase(path).connect() as conn:
        return int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])


def test_campaign_starts_closed_and_restart_does_not_reopen(tmp_path):
    path = tmp_path / "gate.db"
    first = adapter(path)
    with ProjectADatabase(path).connect() as conn:
        assert conn.execute("SELECT status FROM project_a_natural_campaign_gate").fetchone()[0] == "CLOSED"
    assert first.receive(raw(EVENT)).research_wake is False
    assert count(path, "project_a_cases") == 0
    restarted = adapter(path)
    assert restarted.receive(raw({**EVENT, "event_id": "later-closed"})).research_wake is False


def test_one_slot_is_atomic_duplicate_safe_and_blocks_later_event(tmp_path):
    path = tmp_path / "one-shot.db"
    arm_one(path)
    first = adapter(path).receive(raw(EVENT))
    duplicate = adapter(path).receive(raw({**EVENT, "event_id": EVENT["event_id"]}))
    later = deepcopy(EVENT)
    later.update(event_id="natural-later", touch_count=2, source_bar_time="2026-07-20T01:07:00Z")
    blocked = adapter(path).receive(raw(later))
    assert first.research_wake is True
    assert duplicate.deduped is True and duplicate.research_wake is False
    assert blocked.research_wake is False
    assert count(path, "project_a_cases") == 1
    with ProjectADatabase(path).connect() as conn:
        row = conn.execute("SELECT status,consumed_event_id FROM project_a_natural_campaign_gate").fetchone()
        assert row[0] == "CONSUMED" and row[1]


def test_concurrent_distinct_liq_events_create_one_case(tmp_path):
    path = tmp_path / "concurrent.db"
    arm_one(path)
    second = deepcopy(EVENT)
    second.update(event_id="natural-concurrent-2", touch_count=2, source_bar_time="2026-07-20T01:07:00Z")
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda item: adapter(path).receive(raw(item)), [EVENT, second]))
    assert sum(result.research_wake for result in results) == 1
    assert count(path, "project_a_cases") == 1


def test_rollback_closes_unused_slot_and_never_consumes(tmp_path):
    path = tmp_path / "rollback.db"
    arm_one(path)
    with ProjectADatabase(path).transaction(immediate=True) as conn:
        rollback(conn)
    result = adapter(path).receive(raw(EVENT))
    assert result.research_wake is False
    with ProjectADatabase(path).connect() as conn:
        assert conn.execute("SELECT status FROM project_a_natural_campaign_gate").fetchone()[0] == "CLOSED"


def test_a_natural_02_is_explicit_and_preserves_consumed_a_natural_01(tmp_path):
    path = tmp_path / "campaign-two.db"
    adapter(path)
    with ProjectADatabase(path).transaction(immediate=True) as conn:
        arm(conn, campaign_id=A_NATURAL_01)
    assert adapter(path).receive(raw(EVENT)).research_wake is True
    with ProjectADatabase(path).transaction(immediate=True) as conn:
        arm(conn, campaign_id=A_NATURAL_02)
        assert snapshot(conn, campaign_id=A_NATURAL_01)["status"] == "CONSUMED"
        assert snapshot(conn, campaign_id=A_NATURAL_02)["status"] == "ARMED"
    second = tmp_path / "campaign-two-consume.db"
    adapter(second)
    with ProjectADatabase(second).transaction(immediate=True) as conn:
        arm(conn, campaign_id=A_NATURAL_02)
    result = ProjectARawProducerAdapter(
        ProjectAConfig(database_path=second),
        clock=lambda: datetime(2026, 7, 20, 1, 2, 5, tzinfo=timezone.utc),
        natural_ingress=True, campaign_id=A_NATURAL_02,
    ).receive(raw(EVENT))
    assert result.research_wake is True
    with ProjectADatabase(second).connect() as conn:
        assert snapshot(conn, campaign_id=A_NATURAL_02)["status"] == "CONSUMED"


def test_owner_campaign_control_can_initialize_and_arm_inside_transaction(tmp_path, monkeypatch):
    monkeypatch.setattr(campaign_controls, "ACTIVE_CASE_DATABASE", tmp_path / "live.db")
    campaign_controls.arm_campaign(campaign_id=A_NATURAL_02)
    assert campaign_controls.campaign_state(campaign_id=A_NATURAL_02)["status"] == "ARMED"


def test_continuous_production_mode_does_not_consume_acceptance_slots(tmp_path):
    path = tmp_path / "continuous.db"
    live = ProjectARawProducerAdapter(
        ProjectAConfig(database_path=path),
        clock=lambda: datetime(2026, 7, 20, 1, 2, 5, tzinfo=timezone.utc),
        natural_ingress=True,
        campaign_id=None,
    )
    second = deepcopy(EVENT)
    second.update(
        event_id="continuous-second-level",
        source_bar_time="2026-07-20T01:02:01Z",
        created_at_source="2026-07-20T00:31:00Z",
        level_price="3390.00",
        market_price="3389.50",
        source_creation_identity={
            "source_family": "BODY_PIVOT",
            "source_timeframe": "5m",
            "source_pivot_time": "2026-07-20T00:31:00Z",
            "source_sequence": 18,
        },
    )
    assert live.receive(raw(EVENT)).research_wake is True
    assert live.receive(raw(second)).research_wake is True
    assert count(path, "project_a_cases") == 2
    with ProjectADatabase(path).connect() as conn:
        statuses = {
            row["campaign_id"]: row["status"]
            for row in conn.execute("SELECT campaign_id,status FROM project_a_natural_campaign_gate")
        }
    assert statuses == {A_NATURAL_01: "CLOSED", A_NATURAL_02: "CLOSED"}


def test_campaign_blocked_accepted_liq_can_be_reconciled_once(tmp_path):
    path = tmp_path / "reconcile.db"
    blocked = adapter(path).receive(raw(EVENT))
    assert blocked.research_wake is False
    assert count(path, "project_a_cases") == 0
    with ProjectADatabase(path).connect() as conn:
        event_id = conn.execute(
            "SELECT canonical_event_id FROM project_a_producer_events"
        ).fetchone()[0]

    continuous = ProjectARawProducerAdapter(
        ProjectAConfig(database_path=path),
        clock=lambda: datetime(2026, 7, 20, 1, 3, 5, tzinfo=timezone.utc),
        natural_ingress=True,
        campaign_id=None,
    )
    first = continuous.reconcile_accepted_liq(event_id)
    replay = continuous.reconcile_accepted_liq(event_id)
    assert first["queued"] is True and first["reconciled"] is True
    assert replay["duplicate"] is True and replay["case_id"] == first["case_id"]
    assert count(path, "project_a_cases") == 1
    assert count(path, "project_a_analysis_jobs") == 1
    assert count(path, "project_a_liq_research_requests") == 1
    with ProjectADatabase(path).connect() as conn:
        context = json.loads(conn.execute(
            "SELECT request_context_json FROM project_a_analysis_jobs"
        ).fetchone()[0])
        audit = conn.execute(
            "SELECT action FROM project_a_case_audit ORDER BY audit_id DESC LIMIT 1"
        ).fetchone()[0]
    assert context["capture"]["accepted_request"]["structured_reads"]
    assert context["capture"]["accepted_request"]["screenshot_requests"]
    assert audit == "ACCEPTED_LIQ_RECONCILED"


def test_live_runtime_explicitly_uses_continuous_projection():
    source = (Path(__file__).parents[1] / "project_a_ingress/runtime.py").read_text()
    assert "campaign_id=None" in source
