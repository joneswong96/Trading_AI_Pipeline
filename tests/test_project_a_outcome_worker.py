from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
from datetime import datetime, timezone

import httpx
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import ValidationError

from contracts import canonical_json
import project_a_analysis.outcome_worker as outcome_worker_module
from project_a_analysis.outcome_worker import OutcomeWorker
from project_a_capture_service.cdp import CaptureFailure
from project_a_capture_service.outcome_snapshot import snapshot
from project_a_capture_service.schemas import (
    OUTCOME_INPUT_SCHEMA,
    OUTCOME_OUTPUT_SCHEMA,
    OutcomeBar,
    OutcomeSnapshotRequest,
    OutcomeSnapshotResult,
)
from tests.test_project_a_capture_service import (
    NOW,
    TOKEN,
    FakeBackend,
    live_service,
)
from tests.test_project_a_hypothetical_outcomes import _make_candidate


def _request() -> OutcomeSnapshotRequest:
    return OutcomeSnapshotRequest(
        request_id="outcome_poll_" + "a" * 32,
        expected_account="Jonesy_Wong",
        expected_symbol="ICMARKETS:XAUUSD",
    )


def test_fixed_snapshot_is_exact_read_only_chronological_and_hash_bound():
    backend = FakeBackend()
    result = snapshot(_request(), backend=backend, clock=lambda: NOW)
    validated = OutcomeSnapshotResult.model_validate(result).model_dump(mode="json")
    assert backend.read_calls == 1
    assert backend.screenshot_calls == 0
    assert len(validated["bars"]) == 25
    times = [bar["source_bar_time"] for bar in validated["bars"]]
    assert times == sorted(times) and len(set(times)) == 25
    evidence_document = {
        "request_id": validated["request_id"],
        "observed_at": validated["observed_at"],
        "target_id": validated["target_id"],
        "layout_id": validated["layout_id"],
        "bars": validated["bars"],
        "script_sha256": validated["script_sha256"],
    }
    assert validated["evidence_sha256"] == hashlib.sha256(
        canonical_json(evidence_document).encode("utf-8")
    ).hexdigest()


def test_outcome_contract_rejects_unknown_fields_nonfinite_and_bad_ohlc():
    assert OUTCOME_INPUT_SCHEMA["additionalProperties"] is False
    assert OUTCOME_OUTPUT_SCHEMA["additionalProperties"] is False
    with pytest.raises(ValidationError):
        OutcomeSnapshotRequest.model_validate(
            {**_request().model_dump(), "candidate_id": "candidate_" + "b" * 32}
        )
    with pytest.raises(ValidationError):
        OutcomeBar(
            source_bar_time="2026-07-20T01:00:00.000Z",
            timeframe="5s",
            open=3400.0,
            high=float("inf"),
            low=3399.0,
            close=3400.0,
            confirmed=True,
        )
    with pytest.raises(ValidationError):
        OutcomeBar(
            source_bar_time="2026-07-20T01:00:00.000Z",
            timeframe="5s",
            open=3400.0,
            high=3399.0,
            low=3398.0,
            close=3400.0,
            confirmed=True,
        )


def test_duplicate_or_wrong_outcome_target_fails_closed():
    backend = FakeBackend()
    renko = next(target for target in backend.targets if target.layout_id == "YclFo8Ax")
    backend.targets.append(renko)
    with pytest.raises(CaptureFailure, match="TARGET_AMBIGUOUS"):
        snapshot(_request(), backend=backend, clock=lambda: NOW)
    backend = FakeBackend()
    backend.states["renko"]["account_markers"] = []
    with pytest.raises(CaptureFailure, match="ACCOUNT_MISMATCH"):
        snapshot(_request(), backend=backend, clock=lambda: NOW)


def test_authenticated_service_exposes_and_executes_exact_outcome_tool(live_service):
    async def run():
        async with httpx.AsyncClient(
            headers={"Authorization": "Bearer " + TOKEN},
            trust_env=False,
            follow_redirects=False,
            timeout=10,
        ) as client:
            async with streamable_http_client(
                live_service.mcp_url, http_client=client
            ) as streams:
                async with ClientSession(streams[0], streams[1]) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    inventory = {tool.name for tool in tools.tools}
                    assert inventory == {
                        "project_a_capture_snapshot",
                        "project_a_outcome_snapshot",
                    }
                    result = await session.call_tool(
                        "project_a_outcome_snapshot",
                        _request().model_dump(mode="json"),
                    )
                    assert result.isError is False
                    value = OutcomeSnapshotResult.model_validate(
                        result.structuredContent
                    )
                    assert value.request_id == _request().request_id
                    assert len(value.bars) == 25

    asyncio.run(run())


def test_worker_ingests_service_snapshot_and_persists_gap_and_success(
    live_service, tmp_path, monkeypatch
):
    path, _, store, candidate = _make_candidate(tmp_path)
    monkeypatch.setattr(
        outcome_worker_module, "attest_capture_listener", lambda **_kwargs: None
    )
    worker = OutcomeWorker(
        store,
        url=live_service.mcp_url,
        token=TOKEN,
        expected_server_pid=123,
        enabled=True,
        clock=lambda: NOW,
    )
    result = asyncio.run(worker.tick())
    assert result == {"enabled": True, "polled": 1, "failures": 0}
    with sqlite3.connect(path) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM project_a_hypothetical_poll_attempts "
            "WHERE status='SUCCEEDED'"
        ).fetchone()[0] == 1
        assert conn.execute(
            "SELECT COUNT(*) FROM project_a_hypothetical_coverage "
            "WHERE candidate_id=? AND status='GAP'",
            (candidate["candidate_id"],),
        ).fetchone()[0] == 1


def test_one_candidate_ingest_failure_does_not_stop_another(monkeypatch):
    candidates = (
        {"candidate_id": "candidate_" + "1" * 32},
        {"candidate_id": "candidate_" + "2" * 32},
    )

    class Outcomes:
        def __init__(self):
            self.ingested = []
            self.failed = []

        def open_candidates(self):
            return candidates

        def ingest_snapshot(self, candidate_id, *_args, **_kwargs):
            if candidate_id.endswith("1" * 32):
                raise RuntimeError("isolated")
            self.ingested.append(candidate_id)

        def record_poll_failure(self, candidate_id, **_kwargs):
            self.failed.append(candidate_id)

    store = type("Store", (), {"outcomes": Outcomes()})()
    worker = OutcomeWorker(
        store,
        url="http://127.0.0.1:8765/mcp",
        token=TOKEN,
        expected_server_pid=123,
        enabled=True,
        clock=lambda: NOW,
    )
    value = {
        "observed_at": "2026-07-22T03:00:00.000Z",
        "bars": [],
        "evidence_sha256": "f" * 64,
    }

    async def fake_read(_request_id):
        return value

    monkeypatch.setattr(worker, "_read_snapshot", fake_read)
    assert asyncio.run(worker.tick()) == {
        "enabled": True,
        "polled": 1,
        "failures": 1,
    }
    assert store.outcomes.ingested == [candidates[1]["candidate_id"]]
    assert store.outcomes.failed == [candidates[0]["candidate_id"]]


def test_disabled_cli_exits_before_database_or_network(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("PROJECT_A_OUTCOME_TRACKING_ENABLED", raising=False)
    path = tmp_path / "outside-authority.db"
    assert outcome_worker_module.main(["--db", str(path), "--once"]) == 0
    assert not path.exists()
    assert json.loads(capsys.readouterr().out)["enabled"] is False


def test_worker_rejects_non_loopback_url_and_short_token():
    store = type("Store", (), {"outcomes": object()})()
    with pytest.raises(ValueError, match="exact loopback"):
        OutcomeWorker(
            store,
            url="https://example.com/mcp",
            token=TOKEN,
            expected_server_pid=1,
            enabled=True,
        )
    with pytest.raises(ValueError, match="32..256"):
        OutcomeWorker(
            store,
            url="http://127.0.0.1:8765/mcp",
            token="short",
            expected_server_pid=1,
            enabled=True,
        )
