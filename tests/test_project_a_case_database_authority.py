"""Regression coverage for the dedicated Case V1 database boundary."""
from __future__ import annotations

import sqlite3

import pytest

from ingest.project_a.config import ProjectAConfig
from project_a.case_database import (
    ACTIVE_CASE_DATABASE,
    HISTORICAL_PRE_CASE_DATABASE,
    CaseDatabaseAuthorityError,
    require_case_database,
)
from project_a_analysis import cli, console, worker
from project_a_analysis.case_schema import CASE_SCHEMA_CHECKSUM, CASE_SCHEMA_VERSION
from project_a_analysis.store import AnalysisStore


def test_active_defaults_use_the_dedicated_case_database(monkeypatch):
    monkeypatch.delenv("PROJECT_A_DB", raising=False)
    assert worker._parser().parse_args([]).db == str(ACTIVE_CASE_DATABASE)
    assert console._parser().parse_args(["health"]).db == str(ACTIVE_CASE_DATABASE)
    assert cli._parser().parse_args(["health"]).db == str(ACTIVE_CASE_DATABASE)
    assert ProjectAConfig.from_env().database_path == ACTIVE_CASE_DATABASE


def test_historical_pre_case_database_is_rejected_before_opening():
    with pytest.raises(CaseDatabaseAuthorityError, match="historical pre-Case evidence DB"):
        AnalysisStore(HISTORICAL_PRE_CASE_DATABASE)
    with pytest.raises(CaseDatabaseAuthorityError, match="historical pre-Case evidence DB"):
        ProjectAConfig(database_path=HISTORICAL_PRE_CASE_DATABASE)
    with pytest.raises(CaseDatabaseAuthorityError, match="project_a_analysis.worker"):
        worker.main(["--db", str(HISTORICAL_PRE_CASE_DATABASE), "--once"])
    with pytest.raises(CaseDatabaseAuthorityError, match="project_a_analysis.console"):
        console.main(["--db", str(HISTORICAL_PRE_CASE_DATABASE), "health"])


def test_unrelated_production_path_has_no_fallback_and_is_not_created(tmp_path):
    unrelated = ACTIVE_CASE_DATABASE.parent.parent / "not-case-authority.db"
    assert not unrelated.exists()
    with pytest.raises(CaseDatabaseAuthorityError, match="non-authoritative DB"):
        require_case_database(unrelated, surface="test")
    assert not unrelated.exists()


def test_isolated_temporary_case_database_initializes_idempotently_without_outputs(tmp_path):
    database = tmp_path / "isolated-case-v1.db"
    AnalysisStore(database)
    AnalysisStore(database)

    with sqlite3.connect(database) as connection:
        tables = {row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'project_a_case_%'"
        )}
        indexes = {row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'project_a_case_%'"
        )}
        metadata = connection.execute(
            "SELECT version,checksum FROM project_a_case_schema_meta"
        ).fetchall()
        external_counts = {
            table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in (
                "project_a_provider_attempts", "project_a_analysis_captures",
                "project_a_outbox", "project_a_analysis_results", "project_a_analysis_jobs",
            )
        }

    assert {
        "project_a_case_schema_meta", "project_a_cases", "project_a_case_event_history",
        "project_a_case_baselines", "project_a_case_renko_projections",
    } <= tables
    assert {
        "project_a_cases_active_idx", "project_a_case_event_history_case_idx",
        "project_a_case_state_history_case_idx", "project_a_case_renko_projections_case_idx",
    } <= indexes
    assert metadata == [(CASE_SCHEMA_VERSION, CASE_SCHEMA_CHECKSUM)]
    assert external_counts == {key: 0 for key in external_counts}
