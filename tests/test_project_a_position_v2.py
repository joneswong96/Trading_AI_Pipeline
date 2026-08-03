from __future__ import annotations

from datetime import datetime, timezone

import pytest

from project_a.market_profiles import AMEX_SPY_SHADOW_SWING_V1, PROFILE_SCHEMA_VERSION, TIMEFRAMES, XAUUSD_INTRADAY_COMPAT_V1, MarketProfile, ProfileMode, TargetExpiryPolicy
from project_a_analysis.position_store import PositionStore, ensure_position_schema

NOW = datetime(2026, 8, 3, tzinfo=timezone.utc)

def test_profile_vocabulary_policy_and_stable_canonical_sha():
    assert TIMEFRAMES == ("W","D","4H","1H","15m","5m","1m","5s")
    assert XAUUSD_INTRADAY_COMPAT_V1.canonical()["schema"] == PROFILE_SCHEMA_VERSION
    assert XAUUSD_INTRADAY_COMPAT_V1.target_expiry_policy is TargetExpiryPolicy.FIXED_1R_24H
    assert AMEX_SPY_SHADOW_SWING_V1.enabled is False and AMEX_SPY_SHADOW_SWING_V1.target_expiry_policy is TargetExpiryPolicy.NONE
    assert XAUUSD_INTRADAY_COMPAT_V1.canonical_sha256 == XAUUSD_INTRADAY_COMPAT_V1.canonical_sha256
    with pytest.raises(ValueError, match="entry timeframes"):
        MarketProfile("bad","SPY","AMEX",ProfileMode.SWING_V1,("D",),("1H",),("D",),("1H",),TargetExpiryPolicy.NONE)

def test_position_candidate_is_none_target_expiry_and_restart_idempotent(tmp_path):
    path = tmp_path / "position.db"; store = PositionStore(path)
    candidate = store.create_candidate(profile=AMEX_SPY_SHADOW_SWING_V1, idempotency_key="spy-e1-1", direction="LONG", entry_price=600, stop_price=590, origin="CODEX_SIMULATION", at=NOW)
    assert PositionStore(path).create_candidate(profile=AMEX_SPY_SHADOW_SWING_V1, idempotency_key="spy-e1-1", direction="LONG", entry_price=600, stop_price=590, origin="CODEX_SIMULATION", at=NOW) == candidate
    conn = store.database.connect()
    try:
        row = conn.execute("SELECT target_price,expiry_time,status FROM project_a_position_v2_candidates WHERE candidate_id=?",(candidate,)).fetchone()
        assert tuple(row) == (None,None,"OPEN")
    finally: conn.close()
    with pytest.raises(ValueError, match="NONE"):
        store.create_candidate(profile=XAUUSD_INTRADAY_COMPAT_V1,idempotency_key="xau",direction="LONG",entry_price=1,stop_price=0.5,origin="ANALYSIS",at=NOW)
    with pytest.raises(ValueError, match="CODEX_SIMULATION"):
        store.create_candidate(profile=AMEX_SPY_SHADOW_SWING_V1,idempotency_key="spy-analysis",direction="LONG",entry_price=600,stop_price=590,origin="ANALYSIS",at=NOW)
    with pytest.raises(RuntimeError, match="candidate idempotency conflict"):
        store.create_candidate(profile=AMEX_SPY_SHADOW_SWING_V1,idempotency_key="spy-e1-1",direction="LONG",entry_price=601,stop_price=590,origin="CODEX_SIMULATION",at=NOW)

def test_close_policy_evidence_and_simulation_cannot_be_jones(tmp_path):
    store = PositionStore(tmp_path / "position.db")
    candidate = store.create_candidate(profile=AMEX_SPY_SHADOW_SWING_V1,idempotency_key="sim",direction="SHORT",entry_price=600,stop_price=610,origin="CODEX_SIMULATION",at=NOW)
    with pytest.raises(ValueError, match="simulation cannot impersonate Jones"):
        store.close(candidate,reason="JONES",actor="JONES",provenance="manual",idempotency_key="close-jones",at=NOW)
    store.close(candidate,reason="CODEX_SIMULATION",actor="CODEX_SIMULATION",provenance="MANUAL_CODEX_SIMULATION",idempotency_key="close-sim",at=NOW)
    store.close(candidate,reason="CODEX_SIMULATION",actor="CODEX_SIMULATION",provenance="MANUAL_CODEX_SIMULATION",idempotency_key="close-sim",at=NOW)
    with pytest.raises(RuntimeError, match="close idempotency conflict"):
        store.close(candidate,reason="CODEX_SIMULATION",actor="CODEX_SIMULATION",provenance="DIFFERENT",idempotency_key="close-sim",at=NOW)
    conn=store.database.connect()
    try:
        assert conn.execute("SELECT COUNT(*) FROM project_a_position_v2_close_evidence").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM project_a_position_v2_state_history").fetchone()[0] == 2
    finally: conn.close()

def test_position_schema_tamper_fails_closed(tmp_path):
    path=tmp_path / "position.db"; store=PositionStore(path)
    with store.database.transaction(immediate=True) as conn: conn.execute("UPDATE project_a_position_v2_meta SET checksum='bad'")
    with pytest.raises(RuntimeError, match="Position V2 schema mismatch"): PositionStore(path)

def test_existing_profile_document_conflict_fails_closed(tmp_path):
    store = PositionStore(tmp_path / "position.db")
    with store.database.transaction(immediate=True) as conn:
        conn.execute(
            "INSERT INTO project_a_position_v2_profiles VALUES (?,?,?,?,?)",
            (AMEX_SPY_SHADOW_SWING_V1.profile_id, "{}", AMEX_SPY_SHADOW_SWING_V1.canonical_sha256, 0, "2026-08-03T00:00:00.000Z"),
        )
    with pytest.raises(RuntimeError, match="profile identity conflict"):
        store.register_profile(AMEX_SPY_SHADOW_SWING_V1, at=NOW)

def test_schema_refuses_executescript_inside_existing_transaction_and_enabled_is_not_identity(tmp_path):
    store = PositionStore(tmp_path / "position.db")
    with store.database.transaction(immediate=True) as conn:
        with pytest.raises(RuntimeError, match="no active transaction"):
            ensure_position_schema(conn)
    store.register_profile(AMEX_SPY_SHADOW_SWING_V1, at=NOW)
    same_identity_different_declared_state = MarketProfile(
        AMEX_SPY_SHADOW_SWING_V1.profile_id, "SPY", "AMEX", ProfileMode.SWING_V1,
        ("D", "4H", "1H"), ("15m", "5m"), ("W", "D", "4H", "1H"), ("1H",),
        TargetExpiryPolicy.NONE, enabled=True,
    )
    assert same_identity_different_declared_state.canonical_sha256 == AMEX_SPY_SHADOW_SWING_V1.canonical_sha256
    store.register_profile(same_identity_different_declared_state, at=NOW)
    conn = store.database.connect()
    try:
        assert conn.execute("SELECT COUNT(*) FROM project_a_position_v2_profiles").fetchone()[0] == 1
        assert conn.execute("SELECT enabled FROM project_a_position_v2_profiles").fetchone()[0] == 0
    finally: conn.close()
