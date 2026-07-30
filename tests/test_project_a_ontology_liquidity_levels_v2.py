"""Ontology migration acceptance: SNR = Liquidity Levels V2, HPA removed.

Jones's product decision: SNR and Liquidity Levels V2 are one concept and one
evidence authority; there must be no separate SNR study/read/schema and no HPA
anywhere on the active Project A runtime surface. These tests lock that in and
guard against reintroduction.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from capture.base import ROOT
from contracts import PROJECT_A_GRADE_SCHEMA_V1
from ingest.project_a.config import ProjectAConfig
from ingest.project_a.raw_producer_adapter import ProjectARawProducerAdapter
from project_a_analysis.store import AnalysisStore
from project_a_analysis.worker import build_capture_arguments
from project_a_capture_service.plans import PLAN_SHA256S, plan_for_stage, validate_frozen_plans
from project_a_capture_service.schemas import CAPTURE_PLAN_VERSION, CaptureToolRequest

FIXTURE = "fixtures/project_a/section2_producer_events_v1.json"
LL2_READ = "read_9333_xau_liquidity_levels_v2"
LL2_KIND = "LIQUIDITY_LEVELS_V2"

# Current-runtime Project A modules (the active surface). The Section-2 numeric
# subsystem (numeric_state/make_sense/section2_pipeline) is a separate legacy
# model and is intentionally not part of this surface.
ACTIVE_SURFACE = sorted(
    [ROOT / "project_a" / n for n in ("evidence_bundle.py", "case_contract.py", "runtime.py")]
    + list((ROOT / "project_a_analysis").glob("*.py"))
    + list((ROOT / "project_a_capture_service").glob("*.py"))
    + list((ROOT / "project_a_canary").glob("*.py"))
)
# Forbidden markers of the old model: HPA in any form, and the independent
# SNR/HPA study read/kind/regex. Plain "SNR" as an alias in prose is allowed.
FORBIDDEN = re.compile(r"\bHPA\b|SNR_HPA|snr_hpa|SNR\|HPA")


def _baseline_job(tmp_path):
    db = tmp_path / "ontology.db"
    clock = lambda: datetime(2026, 7, 20, 1, 2, 5, tzinfo=timezone.utc)  # noqa: E731
    adapter = ProjectARawProducerAdapter(ProjectAConfig(database_path=db), clock=clock)
    adapter.receive(json.dumps(json.load(open(FIXTURE))["events"][0]).encode())
    store = AnalysisStore(db, now=clock())
    return next(j for j in store.inspect_jobs() if j["stage"] == "LIQ_BASELINE")


def test_liquidity_levels_v2_is_single_level_authority():
    reads = plan_for_stage("LIQ_BASELINE").structured_reads
    ll2 = [r for r in reads if r["read_kind"] == LL2_KIND]
    assert len(ll2) == 1 and ll2[0]["request_id"] == LL2_READ
    assert not any(r["read_kind"] == "SNR_HPA_CONTEXT" for r in reads)
    assert not any("snr" in r["request_id"].lower() for r in reads)


def test_no_second_snr_study_or_read_and_exact_identity():
    capture_src = (ROOT / "project_a_capture_service" / "capture.py").read_text(encoding="utf-8")
    assert 'kind == "LIQUIDITY_LEVELS_V2"' in capture_src
    assert 'SNR_HPA_CONTEXT' not in capture_src
    assert r'_study(chart, r"^Liquidity Levels V2\b")' in capture_src  # exact identity, not a family regex


def test_snr_and_liquidity_levels_v2_are_not_double_counted():
    reads = plan_for_stage("LIQ_BASELINE").structured_reads
    level_reads = [r for r in reads if r["read_kind"] in {LL2_KIND, "SNR_HPA_CONTEXT"}]
    assert len(level_reads) == 1  # one authority, never SNR + Liquidity Levels V2 as two


def test_hpa_absent_from_current_schemas_capture_args_and_grade(tmp_path):
    args = build_capture_arguments(_baseline_job(tmp_path))
    assert "hpa" not in json.dumps(args).lower()
    assert "hpa" not in json.dumps(PROJECT_A_GRADE_SCHEMA_V1).lower()
    assert not any(r["read_kind"] == "SNR_HPA_CONTEXT" for r in args_reads(tmp_path))


def args_reads(tmp_path):
    ctx = json.loads(_baseline_job(tmp_path)["request_context_json"])
    return ctx["capture"]["accepted_request"]["structured_reads"]


def test_active_liq_baseline_plan_has_ll2_and_no_snr_regex_read(tmp_path):
    reads = args_reads(tmp_path)
    ids = {r["request_id"] for r in reads}
    assert LL2_READ in ids
    assert not any(re.search(r"snr|hpa", i, re.I) for i in ids)


def test_capture_plan_version_and_hashes_migrated():
    assert CAPTURE_PLAN_VERSION == "project_a.capture_plan/1.7"
    validate_frozen_plans()  # raises if the frozen hashes do not match the migrated plan
    assert PLAN_SHA256S["LIQ_BASELINE"] == "3f80b90ae8e358604124ce54a02d5a111a881e491f73aa5d491779d256d2548a"


def test_active_surface_rejects_hpa_and_independent_snr():
    offenders = []
    for path in ACTIVE_SURFACE:
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if FORBIDDEN.search(line):
                offenders.append(f"{path.relative_to(ROOT)}:{i}: {line.strip()[:80]}")
    assert offenders == [], "HPA / independent-SNR reintroduced on the active surface:\n" + "\n".join(offenders)


def test_real_adapter_to_capture_boundary_valid_after_migration(tmp_path):
    args = build_capture_arguments(_baseline_job(tmp_path))
    request = CaptureToolRequest.model_validate(args)  # boundary still valid post-migration
    assert request.required_capture_plan_version == "project_a.capture_plan/1.7"
    assert LL2_READ in {r["request_id"] for r in args_reads(tmp_path)}
