"""Guards for the 5B-R5 Session-2/3 SNR/HPA ontology retirement.

The superseded Project A wire-event / analysis / thesis / verdict subsystem, the
Session-4 standalone reviewer, the Session-5 output compiler, the Session-3
capture adapter, and the Pine SNR dashboard were deleted from HEAD. These guards
prove they cannot re-enter the current runtime and that no HPA / independent-SNR
model survives on any current importable Project A surface.
"""
from __future__ import annotations

import importlib
import re

import pytest

from capture.base import ROOT

# Every current importable Project A surface (the modules the runtime can load).
CURRENT_SURFACE = sorted(
    [ROOT / "project_a" / n for n in ("evidence_bundle.py", "case_contract.py", "runtime.py")]
    + list((ROOT / "project_a_analysis").glob("*.py"))
    + list((ROOT / "project_a_capture_service").glob("*.py"))
    + list((ROOT / "project_a_canary").glob("*.py"))
    + list((ROOT / "project_a_ai_review").glob("*.py"))
    + [ROOT / "contracts" / n for n in ("__init__.py", "registry.py", "validation.py")]
    + [ROOT / "ingest" / "project_a" / n
       for n in ("__init__.py", "config.py", "database.py", "raw_producer_adapter.py")]
)
FORBIDDEN = re.compile(r"\bHPA\b|SNR_HPA|snr_hpa|SNR\|HPA")

RETIRED_MODULES = [
    "contracts.event_v1",
    "capture.project_a",
    "capture.project_a.compiler",
    "ingest.project_a.service",
    "ingest.project_a.api",
    "ingest.project_a.event_v1_runtime",
    "project_a_ai_review.service",
    "project_a_ai_review.prompt",
    "output.project_a",
    "project_a.replay",
]

M0_FILES = ["analyze/sop_prompt.py", "config/assets.yaml", "docs/SPEC.md"]


@pytest.mark.parametrize("module", RETIRED_MODULES)
def test_retired_modules_cannot_be_imported(module):
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module(module)


def test_no_hpa_or_independent_snr_on_current_importable_surface():
    offenders = []
    for path in CURRENT_SURFACE:
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if FORBIDDEN.search(line):
                offenders.append(f"{path.relative_to(ROOT)}:{i}: {line.strip()[:80]}")
    assert offenders == [], "HPA / independent-SNR on the current surface:\n" + "\n".join(offenders)


def test_current_case_renko_runtime_imports_and_starts(tmp_path):
    # The current runtime must import and a store must open on a fresh DB.
    import project_a_analysis.store as store_module
    import project_a_analysis.worker  # noqa: F401
    import project_a_capture_service.plans  # noqa: F401
    import project_a_canary.run  # noqa: F401
    from project_a_analysis.console import CaseConsole
    from contracts import PROJECT_A_GRADE_SCHEMA_V1, validate_contract  # noqa: F401
    store = store_module.AnalysisStore(tmp_path / "runtime.db")
    from datetime import datetime, timezone
    assert store.active_cases(at=datetime(2026, 7, 20, tzinfo=timezone.utc)) == []
    assert store.capability_status()["degraded"] is True
    assert CaseConsole(store) is not None


def test_current_ontology_is_liquidity_levels_v2():
    from project_a_capture_service.plans import plan_for_stage
    reads = plan_for_stage("LIQ_BASELINE").structured_reads
    assert any(r["read_kind"] == "LIQUIDITY_LEVELS_V2" for r in reads)
    assert not any(r["read_kind"] == "SNR_HPA_CONTEXT" for r in reads)


def test_m0_analyze_remains_present_and_isolated_from_project_a():
    # The separate pre-Project-A M0 /analyze product is untouched and is not
    # imported by any current Project A runtime module.
    for rel in M0_FILES:
        assert (ROOT / rel).exists()
    for path in CURRENT_SURFACE:
        src = path.read_text(encoding="utf-8")
        assert "import analyze" not in src and "from analyze" not in src
