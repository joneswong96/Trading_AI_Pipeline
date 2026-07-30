"""Durable, non-trading hypothetical 1R candidate and bar-outcome core."""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from contracts import canonical_json


SCHEMA = r"""
CREATE TABLE IF NOT EXISTS project_a_hypothetical_candidates (
 candidate_id TEXT PRIMARY KEY, analysis_id TEXT NOT NULL UNIQUE REFERENCES project_a_analysis_results(analysis_id),
 story_id TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('WAIT_STRUCTURE','OPEN','WIN','LOSE','EXPIRED','AMBIGUOUS')),
 direction TEXT NOT NULL CHECK(direction IN ('LONG','SHORT')), entry_time TEXT NOT NULL, entry_price REAL NOT NULL,
 stop_price REAL, target_price REAL, expiry_time TEXT, capture_manifest_sha256 TEXT NOT NULL,
 created_at TEXT NOT NULL, CHECK((status='WAIT_STRUCTURE' AND stop_price IS NULL AND target_price IS NULL AND expiry_time IS NULL) OR
 (status<>'WAIT_STRUCTURE' AND stop_price IS NOT NULL AND target_price IS NOT NULL AND expiry_time IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS project_a_hypothetical_candidate_state_history (
 state_id INTEGER PRIMARY KEY AUTOINCREMENT, candidate_id TEXT NOT NULL REFERENCES project_a_hypothetical_candidates(candidate_id),
 status TEXT NOT NULL, recorded_at TEXT NOT NULL, detail_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS project_a_hypothetical_bars (
 candidate_id TEXT NOT NULL REFERENCES project_a_hypothetical_candidates(candidate_id), source_bar_time TEXT NOT NULL,
 timeframe TEXT NOT NULL CHECK(timeframe='5s'), open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL, close REAL NOT NULL,
 confirmed INTEGER NOT NULL CHECK(confirmed=1), provenance TEXT NOT NULL, evidence_sha256 TEXT NOT NULL, ingested_at TEXT NOT NULL,
 PRIMARY KEY(candidate_id,source_bar_time,timeframe)
);
CREATE TABLE IF NOT EXISTS project_a_hypothetical_coverage (
 coverage_id INTEGER PRIMARY KEY AUTOINCREMENT, candidate_id TEXT NOT NULL REFERENCES project_a_hypothetical_candidates(candidate_id),
 timeframe TEXT NOT NULL CHECK(timeframe='5s'), start_time TEXT NOT NULL, end_time TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('COMPLETE','GAP')),
 detail_json TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS project_a_hypothetical_snapshots (
 snapshot_id TEXT PRIMARY KEY, candidate_id TEXT NOT NULL REFERENCES project_a_hypothetical_candidates(candidate_id),
 observed_at TEXT NOT NULL, first_bar_time TEXT NOT NULL, last_bar_time TEXT NOT NULL,
 provenance TEXT NOT NULL, evidence_sha256 TEXT NOT NULL, coverage_status TEXT NOT NULL CHECK(coverage_status IN ('COMPLETE','GAP')),
 created_at TEXT NOT NULL, UNIQUE(candidate_id,observed_at)
);
CREATE TABLE IF NOT EXISTS project_a_hypothetical_poll_attempts (
 attempt_id TEXT PRIMARY KEY, candidate_id TEXT NOT NULL REFERENCES project_a_hypothetical_candidates(candidate_id),
 attempted_at TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('SUCCEEDED','FAILED')),
 failure_code TEXT, evidence_sha256 TEXT,
 CHECK((status='SUCCEEDED' AND failure_code IS NULL AND evidence_sha256 IS NOT NULL) OR
       (status='FAILED' AND failure_code IS NOT NULL AND evidence_sha256 IS NULL))
);
CREATE TRIGGER IF NOT EXISTS project_a_hypothetical_bars_no_update
 BEFORE UPDATE ON project_a_hypothetical_bars
 BEGIN SELECT RAISE(ABORT, 'project_a_hypothetical_bars is immutable'); END;
CREATE TRIGGER IF NOT EXISTS project_a_hypothetical_bars_no_delete
 BEFORE DELETE ON project_a_hypothetical_bars
 BEGIN SELECT RAISE(ABORT, 'project_a_hypothetical_bars is immutable'); END;
CREATE TRIGGER IF NOT EXISTS project_a_hypothetical_coverage_no_update
 BEFORE UPDATE ON project_a_hypothetical_coverage
 BEGIN SELECT RAISE(ABORT, 'project_a_hypothetical_coverage is append-only'); END;
CREATE TRIGGER IF NOT EXISTS project_a_hypothetical_coverage_no_delete
 BEFORE DELETE ON project_a_hypothetical_coverage
 BEGIN SELECT RAISE(ABORT, 'project_a_hypothetical_coverage is append-only'); END;
CREATE TRIGGER IF NOT EXISTS project_a_hypothetical_snapshots_no_update
 BEFORE UPDATE ON project_a_hypothetical_snapshots
 BEGIN SELECT RAISE(ABORT, 'project_a_hypothetical_snapshots is immutable'); END;
CREATE TRIGGER IF NOT EXISTS project_a_hypothetical_snapshots_no_delete
 BEFORE DELETE ON project_a_hypothetical_snapshots
 BEGIN SELECT RAISE(ABORT, 'project_a_hypothetical_snapshots is immutable'); END;
CREATE TRIGGER IF NOT EXISTS project_a_hypothetical_candidate_state_no_update
 BEFORE UPDATE ON project_a_hypothetical_candidate_state_history
 BEGIN SELECT RAISE(ABORT, 'project_a_hypothetical_candidate_state_history is append-only'); END;
CREATE TRIGGER IF NOT EXISTS project_a_hypothetical_candidate_state_no_delete
 BEFORE DELETE ON project_a_hypothetical_candidate_state_history
 BEGIN SELECT RAISE(ABORT, 'project_a_hypothetical_candidate_state_history is append-only'); END;
CREATE TRIGGER IF NOT EXISTS project_a_hypothetical_poll_attempts_no_update
 BEFORE UPDATE ON project_a_hypothetical_poll_attempts
 BEGIN SELECT RAISE(ABORT, 'project_a_hypothetical_poll_attempts is append-only'); END;
CREATE TRIGGER IF NOT EXISTS project_a_hypothetical_poll_attempts_no_delete
 BEFORE DELETE ON project_a_hypothetical_poll_attempts
 BEGIN SELECT RAISE(ABORT, 'project_a_hypothetical_poll_attempts is append-only'); END;
"""

_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def ensure_outcome_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)

def _dt(value: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("timestamp must be RFC3339 UTC")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ValueError("timestamp must be RFC3339 UTC") from exc
    return parsed.astimezone(timezone.utc)


def _z(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(
        timespec="milliseconds"
    ).replace("+00:00", "Z")


def _id(prefix: str, value: str) -> str:
    return prefix + hashlib.sha256(value.encode()).hexdigest()[:32]


def _finite(value: Any, field: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ValueError(f"{field} must be finite and positive")
    return float(value)


def _bars(value: Any, entry_time: str) -> list[dict]:
    if not isinstance(value, list) or not value or len(value) > 25:
        raise ValueError("recent_bars must contain 1..25 bars")
    result = []
    previous = None
    for item in value:
        if (
            not isinstance(item, dict)
            or set(item)
            != {"source_bar_time", "open", "high", "low", "close", "confirmed"}
        ):
            raise ValueError("recent bar fields are invalid")
        time = _dt(item["source_bar_time"])
        text = _z(time)
        if item["confirmed"] is not True:
            raise ValueError("recent bars must be confirmed")
        if previous is not None and time <= previous:
            raise ValueError("recent bars must be chronological")
        previous = time
        o, h, low, close = (
            _finite(item[key], key) for key in ("open", "high", "low", "close")
        )
        if h < max(o, close) or low > min(o, close) or h < low:
            raise ValueError("recent bar OHLC is invalid")
        if text <= entry_time:
            result.append(
                {
                    "source_bar_time": text,
                    "open": o,
                    "high": h,
                    "low": low,
                    "close": close,
                    "confirmed": True,
                }
            )
    return result


def _stop(direction: str, entry: float, bars: list[dict]) -> float | None:
    # A confirmed local pivot has exactly three confirmed earlier and later bars.
    pivots = []
    for index in range(3, len(bars) - 3):
        window = bars[index - 3 : index + 4]
        point = bars[index]
        if (
            direction == "LONG"
            and point["low"] < entry
            and all(
                point["low"] < other["low"]
                for offset, other in enumerate(window)
                if offset != 3
            )
        ):
            pivots.append(point["low"])
        if (
            direction == "SHORT"
            and point["high"] > entry
            and all(
                point["high"] > other["high"]
                for offset, other in enumerate(window)
                if offset != 3
            )
        ):
            pivots.append(point["high"])
    return pivots[-1] if pivots else None


def _store_bar(
    conn: sqlite3.Connection,
    *,
    candidate_id: str,
    bar: dict,
    provenance: str,
    evidence_sha256: str,
    ingested_at: str,
) -> None:
    existing = conn.execute(
        "SELECT open,high,low,close "
        "FROM project_a_hypothetical_bars "
        "WHERE candidate_id=? AND source_bar_time=? AND timeframe='5s'",
        (candidate_id, bar["source_bar_time"]),
    ).fetchone()
    identity = (bar["open"], bar["high"], bar["low"], bar["close"])
    if existing is not None:
        if tuple(existing) != identity:
            raise RuntimeError("immutable outcome bar identity conflict")
        return
    conn.execute(
        "INSERT INTO project_a_hypothetical_bars "
        "(candidate_id,source_bar_time,timeframe,open,high,low,close,confirmed,"
        "provenance,evidence_sha256,ingested_at) VALUES (?,?,?,?,?,?,?,1,?,?,?)",
        (
            candidate_id,
            bar["source_bar_time"],
            "5s",
            bar["open"],
            bar["high"],
            bar["low"],
            bar["close"],
            provenance,
            evidence_sha256,
            ingested_at,
        ),
    )


def create_candidate(
    conn: sqlite3.Connection,
    *,
    job: dict,
    grade: dict,
    effective_grade: dict,
    capture: dict | None,
    at: str,
) -> dict | None:
    material = [
        item
        for item in grade.get("material_changes", [])
        if item != "NO_MATERIAL_CHANGE"
    ]
    if not (
        job.get("stage") == "E1_DELTA"
        and grade.get("stage") == "E1_DELTA"
        and material
        and effective_grade.get("entry_decision") == "IN"
        and grade.get("analysis_status") == "COMPLETE"
        and grade.get("evidence_freshness") == "FRESH"
        and grade.get("expected_direction") in ("LONG", "SHORT")
    ):
        return None
    analysis_id = job["analysis_id"]
    existing = conn.execute(
        "SELECT * FROM project_a_hypothetical_candidates WHERE analysis_id=?",
        (analysis_id,),
    ).fetchone()
    if existing:
        return dict(existing)
    if capture is None:
        raise RuntimeError("material executable E1 requires accepted capture evidence")
    if not _SHA256.fullmatch(str(capture.get("manifest_sha256", ""))):
        raise RuntimeError("capture manifest identity is invalid")
    evidence = json.loads(capture["structured_evidence_json"])
    reads = {
        item.get("request_id"): item
        for item in evidence.get("structured_read_results", [])
        if isinstance(item, dict)
    }
    signal = reads.get("read_9333_renko_5s", {}).get("fields", {})
    action = reads.get("read_9333_xau_5s_price_action", {}).get("fields", {})
    entry_time = _z(_dt(signal.get("source_bar_time")))
    entry = _finite(signal.get("signal_price"), "signal_price")
    recent = _bars(action.get("recent_bars"), entry_time)
    if (
        not recent
        or recent[-1]["source_bar_time"] != entry_time
        or recent[-1]["close"] != entry
    ):
        raise RuntimeError("confirmed E1 entry is not bound to the latest 5s close")
    direction = grade["expected_direction"]
    stop = _stop(direction, entry, recent)
    candidate_id = _id("candidate_", analysis_id)
    if stop is None:
        status = "WAIT_STRUCTURE"
        target = expiry = None
    else:
        risk = entry - stop if direction == "LONG" else stop - entry
        if risk <= 0:
            raise RuntimeError("structure stop is not beyond entry")
        target = entry + risk if direction == "LONG" else entry - risk
        expiry = _z(_dt(entry_time) + timedelta(hours=24))
        status = "OPEN"
    conn.execute(
        "INSERT INTO project_a_hypothetical_candidates VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            candidate_id,
            analysis_id,
            job["story_id"],
            status,
            direction,
            entry_time,
            entry,
            stop,
            target,
            expiry,
            capture["manifest_sha256"],
            at,
        ),
    )
    detail = {
        "reason": "CONFIRMED_RENKO_E1",
        "analysis_id": analysis_id,
        "risk_reward": "1:1" if status == "OPEN" else None,
        "pivot_strength": 3,
        "notify_only": True,
    }
    conn.execute(
        "INSERT INTO project_a_hypothetical_candidate_state_history"
        "(candidate_id,status,recorded_at,detail_json) VALUES (?,?,?,?)",
        (candidate_id, status, at, canonical_json(detail)),
    )
    captured_at = _z(_dt(capture["completed_at"]))
    if not _dt(entry_time) <= _dt(captured_at) <= _dt(at):
        raise RuntimeError("capture completion is outside the E1 analysis window")
    for bar in recent:
        _store_bar(
            conn,
            candidate_id=candidate_id,
            bar=bar,
            provenance="E1_ACCEPTED_CAPTURE",
            evidence_sha256=capture["manifest_sha256"],
            ingested_at=at,
        )
    snapshot_id = _id(
        "snapshot_",
        f"{candidate_id}|{captured_at}|{capture['manifest_sha256']}",
    )
    conn.execute(
        "INSERT INTO project_a_hypothetical_snapshots VALUES (?,?,?,?,?,?,?,?,?)",
        (
            snapshot_id,
            candidate_id,
            captured_at,
            recent[0]["source_bar_time"],
            recent[-1]["source_bar_time"],
            "E1_ACCEPTED_CAPTURE",
            capture["manifest_sha256"],
            "COMPLETE",
            at,
        ),
    )
    conn.execute(
        "INSERT INTO project_a_hypothetical_coverage"
        "(candidate_id,timeframe,start_time,end_time,status,detail_json,recorded_at) "
        "VALUES (?,'5s',?,?,'COMPLETE',?,?)",
        (
            candidate_id,
            entry_time,
            captured_at,
            canonical_json({"source": "E1_ACCEPTED_CAPTURE"}),
            at,
        ),
    )
    return {
        "candidate_id": candidate_id,
        "status": status,
        "direction": direction,
        "entry_time": entry_time,
        "entry_price": entry,
        "stop_price": stop,
        "target_price": target,
        "expiry_time": expiry,
    }

class OutcomeStore:
    """Durable API for overlap-proven, confirmed 5s outcome snapshots."""

    def __init__(self, database):
        self.database = database

    def open_candidates(self) -> tuple[dict, ...]:
        conn = self.database.connect()
        try:
            rows = conn.execute(
                "SELECT * FROM project_a_hypothetical_candidates "
                "WHERE status='OPEN' ORDER BY entry_time,candidate_id"
            ).fetchall()
            return tuple(dict(row) for row in rows)
        finally:
            conn.close()

    def record_poll_failure(
        self, candidate_id: str, *, attempted_at: datetime, failure_code: str
    ) -> None:
        if not isinstance(failure_code, str) or not re.fullmatch(
            r"[A-Z][A-Z0-9_]{2,96}", failure_code
        ):
            failure_code = "OUTCOME_POLL_FAILED"
        at = _z(attempted_at)
        attempt_id = _id(
            "outcome_attempt_", f"{candidate_id}|{at}|FAILED|{failure_code}"
        )
        with self.database.transaction(immediate=True) as conn:
            if conn.execute(
                "SELECT 1 FROM project_a_hypothetical_candidates WHERE candidate_id=?",
                (candidate_id,),
            ).fetchone() is None:
                raise KeyError(candidate_id)
            conn.execute(
                "INSERT OR IGNORE INTO project_a_hypothetical_poll_attempts"
                "(attempt_id,candidate_id,attempted_at,status,failure_code,evidence_sha256) "
                "VALUES (?,?,?,'FAILED',?,NULL)",
                (attempt_id, candidate_id, at, failure_code),
            )

    def ingest_snapshot(
        self,
        candidate_id: str,
        bars: list[dict],
        *,
        observed_at: datetime,
        provenance: str,
        evidence_sha256: str,
    ) -> dict:
        now = _z(observed_at)
        if not isinstance(provenance, str) or not provenance.strip() or len(provenance) > 120:
            raise ValueError("snapshot provenance is invalid")
        if not isinstance(evidence_sha256, str) or not _SHA256.fullmatch(evidence_sha256):
            raise ValueError("snapshot evidence SHA-256 is invalid")
        if (
            not isinstance(bars, list)
            or not bars
            or any(
                not isinstance(item, dict)
                or set(item)
                != {
                    "source_bar_time",
                    "timeframe",
                    "open",
                    "high",
                    "low",
                    "close",
                    "confirmed",
                }
                for item in bars
            )
        ):
            raise ValueError("snapshot bars must use the exact 5s contract")
        normalized = _bars(
            [
                {
                    key: item[key]
                    for key in ("source_bar_time", "open", "high", "low", "close", "confirmed")
                }
                for item in bars
                if isinstance(item, dict) and item.get("timeframe") == "5s"
            ],
            "9999-12-31T23:59:59.999Z",
        )
        if len(normalized) != len(bars):
            raise ValueError("snapshot bars must use the exact 5s contract")
        if _dt(normalized[-1]["source_bar_time"]) > _dt(now):
            raise ValueError("snapshot contains a future bar")
        with self.database.transaction(immediate=True) as conn:
            candidate = conn.execute(
                "SELECT * FROM project_a_hypothetical_candidates WHERE candidate_id=?",
                (candidate_id,),
            ).fetchone()
            if candidate is None:
                raise KeyError(candidate_id)
            replay = conn.execute(
                "SELECT * FROM project_a_hypothetical_snapshots "
                "WHERE candidate_id=? AND observed_at=?",
                (candidate_id, now),
            ).fetchone()
            if replay is not None:
                if (
                    replay["evidence_sha256"] != evidence_sha256
                    or replay["provenance"] != provenance
                    or replay["first_bar_time"] != normalized[0]["source_bar_time"]
                    or replay["last_bar_time"] != normalized[-1]["source_bar_time"]
                ):
                    raise RuntimeError("immutable outcome snapshot identity conflict")
                return self._evaluate(conn, candidate_id, now)
            previous = conn.execute(
                "SELECT * FROM project_a_hypothetical_snapshots "
                "WHERE candidate_id=? ORDER BY observed_at DESC LIMIT 1",
                (candidate_id,),
            ).fetchone()
            if previous is None or _dt(now) <= _dt(previous["observed_at"]):
                raise ValueError("snapshot observation time is not monotonic")
            existing_times = {
                row["source_bar_time"]
                for row in conn.execute(
                    "SELECT source_bar_time FROM project_a_hypothetical_bars "
                    "WHERE candidate_id=?",
                    (candidate_id,),
                ).fetchall()
            }
            overlap = bool(
                existing_times.intersection(
                    bar["source_bar_time"] for bar in normalized
                )
            )
            coverage_status = "COMPLETE" if overlap else "GAP"
            for bar in normalized:
                _store_bar(
                    conn,
                    candidate_id=candidate_id,
                    bar=bar,
                    provenance=provenance,
                    evidence_sha256=evidence_sha256,
                    ingested_at=now,
                )
            snapshot_id = _id(
                "snapshot_", f"{candidate_id}|{now}|{evidence_sha256}"
            )
            conn.execute(
                "INSERT INTO project_a_hypothetical_snapshots VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    snapshot_id,
                    candidate_id,
                    now,
                    normalized[0]["source_bar_time"],
                    normalized[-1]["source_bar_time"],
                    provenance,
                    evidence_sha256,
                    coverage_status,
                    now,
                ),
            )
            conn.execute(
                "INSERT INTO project_a_hypothetical_coverage"
                "(candidate_id,timeframe,start_time,end_time,status,detail_json,recorded_at) "
                "VALUES (?,'5s',?,?,?,?,?)",
                (
                    candidate_id,
                    previous["observed_at"],
                    now,
                    coverage_status,
                    canonical_json(
                        {
                            "overlap_proven": overlap,
                            "previous_last_bar_time": previous["last_bar_time"],
                            "current_first_bar_time": normalized[0]["source_bar_time"],
                        }
                    ),
                    now,
                ),
            )
            conn.execute(
                "INSERT OR IGNORE INTO project_a_hypothetical_poll_attempts"
                "(attempt_id,candidate_id,attempted_at,status,failure_code,evidence_sha256) "
                "VALUES (?,?,?,'SUCCEEDED',NULL,?)",
                (
                    _id(
                        "outcome_attempt_",
                        f"{candidate_id}|{now}|SUCCEEDED|{evidence_sha256}",
                    ),
                    candidate_id,
                    now,
                    evidence_sha256,
                ),
            )
            return self._evaluate(conn, candidate_id, now)

    def evaluate(self, candidate_id: str, *, at: datetime) -> dict:
        now = _z(at)
        with self.database.transaction(immediate=True) as conn:
            return self._evaluate(conn, candidate_id, now)

    def _evaluate(
        self, conn: sqlite3.Connection, candidate_id: str, at: str
    ) -> dict:
        candidate = conn.execute(
            "SELECT * FROM project_a_hypothetical_candidates WHERE candidate_id=?",
            (candidate_id,),
        ).fetchone()
        if candidate is None:
            raise KeyError(candidate_id)
        if candidate["status"] != "OPEN":
            return dict(candidate)
        first_gap = conn.execute(
            "SELECT start_time FROM project_a_hypothetical_coverage "
            "WHERE candidate_id=? AND status='GAP' ORDER BY start_time LIMIT 1",
            (candidate_id,),
        ).fetchone()
        expiry = _dt(candidate["expiry_time"])
        rows = conn.execute(
            "SELECT * FROM project_a_hypothetical_bars "
            "WHERE candidate_id=? AND source_bar_time>? AND source_bar_time<=? "
            "ORDER BY source_bar_time",
            (candidate_id, candidate["entry_time"], candidate["expiry_time"]),
        ).fetchall()
        for bar in rows:
            if (
                first_gap is not None
                and _dt(first_gap["start_time"]) <= _dt(bar["source_bar_time"])
            ):
                break
            hit_tp = (
                bar["high"] >= candidate["target_price"]
                if candidate["direction"] == "LONG"
                else bar["low"] <= candidate["target_price"]
            )
            hit_sl = (
                bar["low"] <= candidate["stop_price"]
                if candidate["direction"] == "LONG"
                else bar["high"] >= candidate["stop_price"]
            )
            if hit_tp and hit_sl:
                return self._transition(
                    conn,
                    candidate,
                    "AMBIGUOUS",
                    at,
                    {"bar_time": bar["source_bar_time"], "same_smallest_bar": True},
                )
            if hit_tp:
                return self._transition(
                    conn, candidate, "WIN", at, {"bar_time": bar["source_bar_time"]}
                )
            if hit_sl:
                return self._transition(
                    conn, candidate, "LOSE", at, {"bar_time": bar["source_bar_time"]}
                )
        latest_coverage = conn.execute(
            "SELECT MAX(end_time) AS end_time FROM project_a_hypothetical_coverage "
            "WHERE candidate_id=? AND status='COMPLETE'",
            (candidate_id,),
        ).fetchone()["end_time"]
        if (
            _dt(at) >= expiry
            and first_gap is None
            and latest_coverage is not None
            and _dt(latest_coverage) >= expiry
        ):
            return self._transition(
                conn,
                candidate,
                "EXPIRED",
                at,
                {"expiry_time": candidate["expiry_time"], "coverage_complete": True},
            )
        return dict(candidate)

    def _transition(
        self,
        conn: sqlite3.Connection,
        candidate: sqlite3.Row,
        status: str,
        at: str,
        detail: dict,
    ) -> dict:
        cursor = conn.execute(
            "UPDATE project_a_hypothetical_candidates SET status=? "
            "WHERE candidate_id=? AND status='OPEN'",
            (status, candidate["candidate_id"]),
        )
        if cursor.rowcount != 1:
            raise RuntimeError("outcome transition lost its OPEN state")
        conn.execute(
            "INSERT INTO project_a_hypothetical_candidate_state_history"
            "(candidate_id,status,recorded_at,detail_json) VALUES (?,?,?,?)",
            (candidate["candidate_id"], status, at, canonical_json(detail)),
        )
        return dict(
            conn.execute(
                "SELECT * FROM project_a_hypothetical_candidates WHERE candidate_id=?",
                (candidate["candidate_id"],),
            ).fetchone()
        )
