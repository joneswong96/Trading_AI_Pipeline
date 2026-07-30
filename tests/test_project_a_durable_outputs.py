"""Durable Project A output gate: isolated SQLite and injected writers only."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
from datetime import timedelta

import pytest

from project_a.durable_outputs import DurableOutputDispatcher
from project_a_analysis.output_worker import main as output_worker_main
import project_a_analysis.output_worker as output_worker_module
from tests import test_project_a_analysis_worker as worker_tests


def _rows(path):
    import sqlite3
    with sqlite3.connect(path) as conn:
        return conn.execute(
            "SELECT o.*,d.destination,d.status,d.attempt_count FROM project_a_durable_outputs o "
            "JOIN project_a_durable_output_destinations d ON d.output_id=o.output_id "
            "ORDER BY o.created_at,d.destination"
        ).fetchall()


def test_baseline_is_atomically_queued_for_both_safe_destinations(tmp_path):
    path, clock, ingest, store, _, _, worker = worker_tests.make_system(tmp_path)
    assert ingest.receive(worker_tests.raw(worker_tests.liq())).accepted
    assert worker.tick()["status"] == "COMPLETED"
    rows = _rows(path)
    assert len(rows) == 2 and {r[9] for r in rows} == {"TELEGRAM", "NOTION_CALL_LOG_V1"}
    payload = json.loads(rows[0][6])
    assert "AI ESTIMATE (uncalibrated): SHORT WIN%" in payload["TELEGRAM"]
    assert "BASELINE WATCH" in payload["TELEGRAM"]
    assert "Opportunity B+ | Setup REJECTION" in payload["TELEGRAM"]
    assert payload["NOTION_CALL_LOG_V1"]["dir"] == "short"
    assert payload["NOTION_CALL_LOG_V1"]["engine"] == "LIQ_V2"
    assert payload["NOTION_CALL_LOG_V1"]["raw"] == ""


def test_nonmaterial_e1_has_no_normal_output_but_material_e1_does(tmp_path):
    path, clock, ingest, store, _, provider, worker = worker_tests.make_system(tmp_path)
    ingest.receive(worker_tests.raw(worker_tests.liq()))
    worker.tick()
    baseline_rows = len(_rows(path))
    original = provider.invoke
    def no_change(**kwargs):
        response = original(**kwargs)
        if kwargs["job"]["stage"] == "E1_DELTA":
            response = replace(response, grade={**response.grade, "what_changed": ["NO_MATERIAL_CHANGE"], "material_changes": []})
        return response
    provider.invoke = no_change
    ingest.receive(worker_tests.raw(worker_tests.e1(1)))
    worker.tick()
    assert len(_rows(path)) == baseline_rows
    provider.invoke = original
    ingest.receive(worker_tests.raw(worker_tests.e1(2)))
    worker.tick()
    assert len(_rows(path)) == baseline_rows + 2
    with sqlite3.connect(path) as conn:
        payload = json.loads(conn.execute(
            "SELECT payload_json FROM project_a_durable_outputs "
            "WHERE output_kind='E1_UPDATE'"
        ).fetchone()[0])
    assert "Material changes 1" in payload["TELEGRAM"]


def test_destination_failure_isolated_and_restart_does_not_duplicate(tmp_path):
    path, clock, ingest, store, _, _, worker = worker_tests.make_system(tmp_path)
    ingest.receive(worker_tests.raw(worker_tests.liq()))
    worker.tick()
    delivered = []
    dispatcher = DurableOutputDispatcher(store.database, {
        "TELEGRAM": lambda payload: delivered.append(payload),
        "NOTION_CALL_LOG_V1": lambda _payload: (_ for _ in ()).throw(RuntimeError("down")),
    })
    assert dispatcher.dispatch_once(worker_id="test", at=clock())
    assert dispatcher.dispatch_once(worker_id="test", at=clock())
    rows = _rows(path)
    statuses = {r[9]: r[10] for r in rows}
    assert statuses["TELEGRAM"] == "DELIVERED" and statuses["NOTION_CALL_LOG_V1"] == "PENDING"
    # Reopening the store is restart recovery; already delivered Telegram is never resent.
    restarted = type(store)(path, now=clock.value)
    again = DurableOutputDispatcher(restarted.database, {"TELEGRAM": lambda p: delivered.append(p)})
    assert not again.dispatch_once(worker_id="restart", at=clock.value + timedelta(seconds=1))
    assert len(delivered) == 1


def test_abandoned_processing_lease_is_recovered_after_restart(tmp_path):
    path, clock, ingest, store, _, _, worker = worker_tests.make_system(tmp_path)
    ingest.receive(worker_tests.raw(worker_tests.liq()))
    worker.tick()
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE project_a_durable_output_destinations SET status='PROCESSING',claimed_at='2026-07-20T00:00:00.000Z' WHERE destination='TELEGRAM'")
        conn.commit()
    delivered = []
    dispatcher = DurableOutputDispatcher(store.database, {"TELEGRAM": delivered.append})
    assert dispatcher.dispatch_once(worker_id="recovery", at=clock.value)
    assert dispatcher.dispatch_once(worker_id="recovery", at=clock.value)
    assert len(delivered) == 1
    with sqlite3.connect(path) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM project_a_durable_output_attempts "
            "WHERE destination='TELEGRAM' AND outcome='RECOVERED'"
        ).fetchone()[0] == 1


def test_jones_close_is_durably_output_once_and_schema_tamper_fails_closed(tmp_path):
    path, clock, ingest, store, _, _, worker = worker_tests.make_system(tmp_path)
    ingest.receive(worker_tests.raw(worker_tests.liq()))
    worker.tick()
    story_id = store.active_cases(at=clock.value)[0]["story_id"]
    store.close_story(story_id, decision="SKIPPED", at=clock())
    store.close_story(story_id, decision="SKIPPED", at=clock())
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM project_a_durable_outputs WHERE output_kind='JONES_DECISION'").fetchone()[0] == 1
        conn.execute("UPDATE project_a_durable_output_meta SET checksum='bad'")
        conn.commit()
    with pytest.raises(RuntimeError, match="durable output schema mismatch"):
        type(store)(path, now=clock.value)


def test_payload_rejects_secret_like_or_oversized_fields():
    from project_a.durable_outputs import format_result
    grade = worker_tests.grade({"stage": "LIQ_BASELINE", "analysis_id": "analysis_" + "a" * 32,
                                "story_id": "story_" + "b" * 32, "parent_analysis_id": None, "e1_count": 0})
    # The formatter is deliberately independent of evidence/rationale; secrets
    # cannot reach it through those large raw fields.
    grade["analysis_id"] = "analysis_" + "a" * 32
    kind, text = format_result(case_id="case_" + "b" * 32, grade=grade)
    assert kind == "BASELINE" and len(text) <= 1024 and "\n" in text
    with pytest.raises(ValueError, match="unsafe or oversized"):
        format_result(case_id="case_token=must-not-leak", grade=grade)
    with pytest.raises(ValueError, match="unsafe or oversized"):
        format_result(case_id="case_" + "x" * 2000, grade=grade)


def test_payload_integrity_failure_dead_letters_without_remote_call_or_queue_block(tmp_path):
    path, clock, ingest, store, _, _, worker = worker_tests.make_system(tmp_path)
    ingest.receive(worker_tests.raw(worker_tests.liq()))
    worker.tick()
    with sqlite3.connect(path) as conn:
        conn.execute("DROP TRIGGER project_a_durable_outputs_no_update")
        conn.execute(
            "UPDATE project_a_durable_outputs SET payload_json='{}'"
        )
        conn.commit()
    remote_calls = []
    dispatcher = DurableOutputDispatcher(
        store.database,
        {
            "TELEGRAM": remote_calls.append,
            "NOTION_CALL_LOG_V1": remote_calls.append,
        },
    )
    assert dispatcher.dispatch_once(worker_id="integrity", at=clock())
    assert dispatcher.dispatch_once(worker_id="integrity", at=clock())
    assert dispatcher.dispatch_once(worker_id="integrity", at=clock()) is False
    assert remote_calls == []
    with sqlite3.connect(path) as conn:
        rows = conn.execute(
            "SELECT destination,status,last_error_code "
            "FROM project_a_durable_output_destinations ORDER BY destination"
        ).fetchall()
    assert rows == [
        ("NOTION_CALL_LOG_V1", "DEAD_LETTER", "PAYLOAD_INTEGRITY_FAILURE"),
        ("TELEGRAM", "DEAD_LETTER", "PAYLOAD_INTEGRITY_FAILURE"),
    ]


def test_disabled_output_worker_does_not_consume_pending_attempt(tmp_path, monkeypatch):
    path, clock, ingest, store, _, _, worker = worker_tests.make_system(tmp_path)
    ingest.receive(worker_tests.raw(worker_tests.liq()))
    worker.tick()
    monkeypatch.delenv("PROJECT_A_OUTPUTS_ENABLED", raising=False)
    assert output_worker_main(["--db", str(path), "--once"]) == 2
    with sqlite3.connect(path) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM project_a_durable_output_attempts"
        ).fetchone()[0] == 0
        assert {
            row[0] for row in conn.execute(
                "SELECT status FROM project_a_durable_output_destinations"
            ).fetchall()
        } == {"PENDING"}


def test_enabled_once_worker_uses_explicit_runtime_composition_without_network(
    tmp_path, monkeypatch,
):
    path, clock, ingest, store, _, _, worker = worker_tests.make_system(tmp_path)
    ingest.receive(worker_tests.raw(worker_tests.liq()))
    worker.tick()
    delivered = []
    monkeypatch.setenv("PROJECT_A_OUTPUTS_ENABLED", "1")
    monkeypatch.setattr(
        output_worker_module,
        "writers_from_environment",
        lambda: {
            "TELEGRAM": lambda payload: delivered.append(("TELEGRAM", payload)),
            "NOTION_CALL_LOG_V1": lambda payload: delivered.append(
                ("NOTION_CALL_LOG_V1", payload)
            ),
        },
    )
    assert output_worker_main(["--db", str(path), "--once"]) == 0
    assert len(delivered) == 1
    with sqlite3.connect(path) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM project_a_durable_output_destinations "
            "WHERE status='DELIVERED'"
        ).fetchone()[0] == 1


def test_environment_composition_maps_existing_publishers_without_sending(monkeypatch):
    calls = []

    class FakeTelegram:
        def enabled(self):
            return True

        def push(self, payload):
            calls.append(("telegram", payload))

    class FakeNotion:
        def enabled(self):
            return True

        def log(self, call, body):
            calls.append(("notion", call, body))

    monkeypatch.setenv("PROJECT_A_OUTPUTS_ENABLED", "1")
    monkeypatch.setattr(output_worker_module, "TelegramPublisher", FakeTelegram)
    monkeypatch.setattr(output_worker_module, "NotionLogger", FakeNotion)
    writers = output_worker_module.writers_from_environment()
    writers["TELEGRAM"]("message")
    writers["NOTION_CALL_LOG_V1"]({"reason": "safe summary"})
    assert calls == [
        ("telegram", "message"),
        ("notion", {"reason": "safe summary"}, "safe summary"),
    ]


@pytest.mark.parametrize(
    ("decision", "notion_status"),
    [("ENTERED", "IN_TRADE"), ("SKIPPED", "CLOSED")],
)
def test_jones_decision_output_is_notify_only_and_maps_call_log_status(
    tmp_path, decision, notion_status,
):
    path, clock, ingest, store, _, _, worker = worker_tests.make_system(tmp_path)
    ingest.receive(worker_tests.raw(worker_tests.liq()))
    worker.tick()
    story_id = store.active_cases(at=clock.value)[0]["story_id"]
    store.close_story(story_id, decision=decision, at=clock())
    with sqlite3.connect(path) as conn:
        payload = json.loads(conn.execute(
            "SELECT payload_json FROM project_a_durable_outputs "
            "WHERE output_kind='JONES_DECISION'"
        ).fetchone()[0])
    assert "Notify-only — no order" in payload["TELEGRAM"]
    assert payload["NOTION_CALL_LOG_V1"]["thesis_status"] == notion_status
