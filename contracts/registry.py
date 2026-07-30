"""Pinned names and files for the frozen Project A contracts.

The Session-2/3 wire / canonical-event / analysis-request / verdict / thesis
schemas (the legacy SNR/wire ontology) were retired in the 5B-R5 ontology retirement; git
history preserves them. Only the current Project A Grade contract remains.
"""
from __future__ import annotations

from pathlib import Path

PROJECT_A_GRADE_SCHEMA_V1 = "PROJECT_A_GRADE_SCHEMA_V1"
PROJECT_A_GRADE_SCHEMA_V2 = "PROJECT_A_GRADE_SCHEMA_V2"

SCHEMA_DIR = Path(__file__).with_name("schemas")
SCHEMA_FILES = {
    PROJECT_A_GRADE_SCHEMA_V1: SCHEMA_DIR / "project_a_grade_schema_v1.json",
    PROJECT_A_GRADE_SCHEMA_V2: SCHEMA_DIR / "project_a_grade_schema_v2.json",
}


def schema_path(contract: str) -> Path:
    try:
        return SCHEMA_FILES[contract]
    except KeyError as exc:
        raise KeyError(f"unsupported contract: {contract}") from exc
