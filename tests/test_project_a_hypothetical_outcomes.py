from __future__ import annotations

import hashlib
import sqlite3
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from project_a_analysis.store import CapturedEvidence
from project_a_analysis.worker import AnalysisWorker
from tests import test_project_a_analysis_worker as worker_tests


UTC = timezone.utc


def _z(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="milliseconds").replace(
        "+00:00", "Z"
    )


def _structure_bars(*, with_short_pivot: bool = True) -> list[dict]:
    start = datetime(2026, 7, 20, 1, 0, tzinfo=UTC)
    bars = []
    for index in range(25):
        close = 3400.0 + ((index % 3) - 1) * 0.1
        high = close + 0.5
        low = close - 0.5
        if with_short_pivot and index == 18:
            high = 3410.0
        if index == 24:
            close = 3400.0
            high = 3400.5
            low = 3399.5
        bars.append(
            {
                "source_bar_time": _z(start + timedelta(seconds=5 * index)),
                "open": close,
                "high": high,
                "low": low,
                "close": close,
                "confirmed": True,
            }
        )
    return bars


class OutcomeCapture(worker_tests.CompleteCapture):
    def __init__(self, root, *, with_short_pivot: bool = True):
        super().__init__(root)
        self.with_short_pivot = with_short_pivot

    def capture(self, job):
        evidence: CapturedEvidence = super().capture(job)
        if job["stage"] != "E1_DELTA":
            return evidence
        structured = deepcopy(evidence.structured_evidence)
        reads = {
            item["request_id"]: item
            for item in structured["structured_read_results"]
        }
        reads["read_9333_renko_5s"]["fields"].update(
            {
                "signal_price": 3400.0,
                "source_bar_time": "2026-07-20T01:02:00.000Z",
                "confirmed": True,
            }
        )
        reads["read_9333_xau_5s_price_action"]["fields"]["recent_bars"] = (
            _structure_bars(with_short_pivot=self.with_short_pivot)
        )
        return replace(evidence, structured_evidence=structured)


class ExecutableProvider(worker_tests.FakeProvider):
    def invoke(self, **kwargs):
        response = super().invoke(**kwargs)
        if kwargs["job"]["stage"] != "E1_DELTA":
            return response
        grade = {
            **response.grade,
            "entry_decision": "IN",
            "entry_gate": "E1_REVIEWED",
        }
        return replace(response, grade=grade)


def _make_candidate(tmp_path, *, with_short_pivot: bool = True):
    path, clock, ingest, store, _, _, _ = worker_tests.make_system(tmp_path)
    capture = OutcomeCapture(
        tmp_path / "outcome-evidence", with_short_pivot=with_short_pivot
    )
    provider = ExecutableProvider()
    worker = AnalysisWorker(
        store=store,
        capture=capture,
        provider=provider,
        worker_id="outcome-test-worker",
        clock=clock,
    )
    assert ingest.receive(worker_tests.raw(worker_tests.liq())).accepted
    assert worker.tick()["status"] == "COMPLETED"
    assert ingest.receive(worker_tests.raw(worker_tests.e1(1))).accepted
    assert worker.tick()["status"] == "COMPLETED"
    with sqlite3.connect(path) as conn:
        conn.row_factory = sqlite3.Row
        candidate = conn.execute(
            "SELECT * FROM project_a_hypothetical_candidates"
        ).fetchone()
    assert candidate is not None
    return path, clock, store, dict(candidate)


def _snapshot_bar(time: datetime, *, high: float, low: float) -> dict:
    return {
        "source_bar_time": _z(time),
        "timeframe": "5s",
        "open": (high + low) / 2,
        "high": high,
        "low": low,
        "close": (high + low) / 2,
        "confirmed": True,
    }


def test_material_executable_e1_locks_entry_latest_pivot_and_exact_1r(tmp_path):
    path, _, _, candidate = _make_candidate(tmp_path)
    assert candidate["status"] == "OPEN"
    assert candidate["direction"] == "SHORT"
    assert candidate["entry_time"] == "2026-07-20T01:02:00.000Z"
    assert candidate["entry_price"] == 3400.0
    assert candidate["stop_price"] == 3410.0
    assert candidate["target_price"] == 3390.0
    assert candidate["expiry_time"] == "2026-07-21T01:02:00.000Z"
    with sqlite3.connect(path) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM project_a_hypothetical_candidates"
        ).fetchone()[0] == 1
        assert conn.execute(
            "SELECT COUNT(*) FROM project_a_hypothetical_snapshots"
        ).fetchone()[0] == 1
        assert conn.execute(
            "SELECT COUNT(*) FROM project_a_hypothetical_bars"
        ).fetchone()[0] == 25


def test_no_confirmed_structure_stop_waits_without_inventing_levels(tmp_path):
    _, _, _, candidate = _make_candidate(
        tmp_path, with_short_pivot=False
    )
    assert candidate["status"] == "WAIT_STRUCTURE"
    assert candidate["stop_price"] is None
    assert candidate["target_price"] is None
    assert candidate["expiry_time"] is None


@pytest.mark.parametrize(
    ("high", "low", "expected"),
    [
        (3401.0, 3389.0, "WIN"),
        (3411.0, 3399.0, "LOSE"),
        (3411.0, 3389.0, "AMBIGUOUS"),
    ],
)
def test_finest_confirmed_bar_resolves_win_lose_or_same_bar_ambiguous(
    tmp_path, high, low, expected
):
    _, _, store, candidate = _make_candidate(tmp_path)
    result = store.outcomes.ingest_snapshot(
        candidate["candidate_id"],
        [
            _snapshot_bar(
                datetime(2026, 7, 20, 1, 2, tzinfo=UTC),
                high=3400.5,
                low=3399.5,
            ),
            _snapshot_bar(
                datetime(2026, 7, 20, 1, 2, 5, tzinfo=UTC),
                high=high,
                low=low,
            ),
        ],
        observed_at=datetime(2026, 7, 20, 1, 2, 10, tzinfo=UTC),
        provenance="TEST_READ_ONLY_SNAPSHOT",
        evidence_sha256="b" * 64,
    )
    assert result["status"] == expected


def test_missing_overlap_fails_closed_even_when_visible_bar_hits_target(tmp_path):
    path, _, store, candidate = _make_candidate(tmp_path)
    result = store.outcomes.ingest_snapshot(
        candidate["candidate_id"],
        [
            _snapshot_bar(
                datetime(2026, 7, 20, 1, 10, tzinfo=UTC),
                high=3401.0,
                low=3380.0,
            )
        ],
        observed_at=datetime(2026, 7, 20, 1, 10, 5, tzinfo=UTC),
        provenance="TEST_READ_ONLY_SNAPSHOT",
        evidence_sha256="c" * 64,
    )
    assert result["status"] == "OPEN"
    with sqlite3.connect(path) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM project_a_hypothetical_coverage "
            "WHERE candidate_id=? AND status='GAP'",
            (candidate["candidate_id"],),
        ).fetchone()[0] == 1


def test_complete_observation_through_24h_expires_and_post_expiry_hit_is_ignored(
    tmp_path,
):
    _, _, store, candidate = _make_candidate(tmp_path)
    entry_bar = _snapshot_bar(
        datetime(2026, 7, 20, 1, 2, tzinfo=UTC),
        high=3400.5,
        low=3399.5,
    )
    post_expiry_hit = _snapshot_bar(
        datetime(2026, 7, 21, 1, 2, 5, tzinfo=UTC),
        high=3400.0,
        low=3380.0,
    )
    result = store.outcomes.ingest_snapshot(
        candidate["candidate_id"],
        [entry_bar, post_expiry_hit],
        observed_at=datetime(2026, 7, 21, 1, 2, 10, tzinfo=UTC),
        provenance="TEST_READ_ONLY_SNAPSHOT",
        evidence_sha256="d" * 64,
    )
    assert result["status"] == "EXPIRED"


def test_snapshot_replay_is_idempotent_but_same_time_identity_conflict_fails(
    tmp_path,
):
    path, _, store, candidate = _make_candidate(tmp_path)
    bars = [
        _snapshot_bar(
            datetime(2026, 7, 20, 1, 2, tzinfo=UTC),
            high=3400.5,
            low=3399.5,
        )
    ]
    observed = datetime(2026, 7, 20, 1, 2, 10, tzinfo=UTC)
    first = store.outcomes.ingest_snapshot(
        candidate["candidate_id"],
        bars,
        observed_at=observed,
        provenance="TEST_READ_ONLY_SNAPSHOT",
        evidence_sha256="e" * 64,
    )
    replay = store.outcomes.ingest_snapshot(
        candidate["candidate_id"],
        bars,
        observed_at=observed,
        provenance="TEST_READ_ONLY_SNAPSHOT",
        evidence_sha256="e" * 64,
    )
    assert first["status"] == replay["status"] == "OPEN"
    with sqlite3.connect(path) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM project_a_hypothetical_snapshots"
        ).fetchone()[0] == 2
    with pytest.raises(RuntimeError, match="snapshot identity conflict"):
        store.outcomes.ingest_snapshot(
            candidate["candidate_id"],
            bars,
            observed_at=observed,
            provenance="TEST_READ_ONLY_SNAPSHOT",
            evidence_sha256=hashlib.sha256(b"different").hexdigest(),
        )
