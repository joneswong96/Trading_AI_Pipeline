"""Focused regression coverage for the M0 quarantine boundary."""
from __future__ import annotations

import sqlite3

import pytest

from capture.base import ROOT

from project_a.authority import assert_no_legacy_level_dependency, load_current_authority_configuration
from project_a.case_contract import is_case_creation_event
from project_a_analysis.store import AnalysisStore
from project_a_capture_service.plans import plan_for_stage


def test_current_authority_document_and_config_define_one_read_only_topology():
    document = (ROOT / "docs/project_a/CURRENT_AUTHORITY.md").read_text(encoding="utf-8")
    config = load_current_authority_configuration(ROOT / "config/project_a.yaml")
    assert "V1 SOURCE COMPLETE / CONTROLLED-SHADOW" in document
    assert "NATURAL LIQ INTAKE＋CAPTURE PROVEN / LIVE AI ACTIVATION PENDING" in document
    assert "natural-market AI/output acceptance" in document
    assert "explicitly not" in document
    assert config["project_a"]["topology"]["capture_service"]["port"] == 8765
    assert config["project_a"]["topology"]["primary_cdp_port"] == 9333
    assert config["project_a"]["topology"]["acceptance_only_cdp_port"] == 4999
    assert config["project_a"]["topology"]["case_v1_db"] == "storage/project_a_case.db"
    assert config["project_a"]["topology"]["historical_pre_case_db"] == "storage/project_a.db"
    assert config["project_a"]["topology"]["legacy_m0_port_8000"] == "quarantined_not_project_a"
    assert set(config["project_a"]["outputs"].values()) == {"disabled"}
    assert_no_legacy_level_dependency(config, surface="configuration")


def test_active_authority_configuration_fails_closed_on_retired_level_dependency(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("project_a:\n  level_dependency: independent_snr\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="retired level authority"):
        load_current_authority_configuration(bad)


def test_active_capture_plan_has_no_parallel_snr_or_hpa_authority():
    reads = plan_for_stage("LIQ_BASELINE").structured_reads
    level_reads = [read for read in reads if read["read_kind"] == "LIQUIDITY_LEVELS_V2"]
    assert len(level_reads) == 1
    assert_no_legacy_level_dependency(reads, surface="capture plan")


def test_m0_sources_are_parked_and_port_8000_cannot_start_by_default():
    parked = (
        "analyze/sop_prompt.py", "config/assets.yaml", "ingest/parser.py",
        "ingest/trigger.py", "ingest/webhook_server.py",
    )
    for relative in parked:
        assert "QUARANTINED / PARKED" in (ROOT / relative).read_text(encoding="utf-8")
    server = (ROOT / "ingest/webhook_server.py").read_text(encoding="utf-8")
    assert "M0_PARKED_REACTIVATION_ACK" in server
    assert "JONES_APPROVED_M0_REACTIVATION" in server


def test_liq_touch_is_sole_creator_and_only_e1_queues_incremental_review():
    approved = {
        "event": "LIQ_TOUCH", "producer_id": "LIQ_V2", "producer_revision": "9",
        "symbol": "XAUUSD", "feed": "ICMARKETS", "anchor_timeframe": "5m",
        "confirmed": True, "touch_count": 1,
    }
    assert is_case_creation_event(approved)
    assert not is_case_creation_event({**approved, "event": "RENKO_E1"})
    source = (ROOT / "project_a_analysis/store.py").read_text(encoding="utf-8")
    assert 'if observation["event_name"] == "RENKO_E1":' in source
    assert '"queued": facts["event"] == "RENKO_E1"' in source


def test_real_analysis_store_initializes_case_schema_in_isolated_db(tmp_path):
    database = tmp_path / "isolated-case.db"
    AnalysisStore(database)
    connection = sqlite3.connect(database)
    try:
        tables = {row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'project_a_case_%'"
        )}
    finally:
        connection.close()
    assert {"project_a_case_schema_meta", "project_a_cases", "project_a_case_baselines"} <= tables
