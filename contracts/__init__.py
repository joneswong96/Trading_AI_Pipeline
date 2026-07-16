"""Frozen Project A contract registry and validation helpers."""

from .registry import (
    AI_VERDICT_SCHEMA_V1,
    ANALYSIS_REQUEST_SCHEMA_V1,
    EVENT_SCHEMA_V0_2,
    PROJECT_A_CANONICAL_EVENT_V1,
    PROJECT_A_WIRE_EVENT_V1,
    THESIS_SCHEMA_V1,
)
from .event_v1 import (
    canonicalize_wire_event_v1,
    read_project_a_event,
    semantic_evidence_projection,
    validate_canonical_event_v1,
    validate_legacy_event_v0_2,
    validate_wire_event_v1,
)
from .validation import ContractError, canonical_json, canonical_json_bytes, validate_contract

__all__ = [
    "AI_VERDICT_SCHEMA_V1",
    "ANALYSIS_REQUEST_SCHEMA_V1",
    "ContractError",
    "EVENT_SCHEMA_V0_2",
    "PROJECT_A_CANONICAL_EVENT_V1",
    "PROJECT_A_WIRE_EVENT_V1",
    "THESIS_SCHEMA_V1",
    "canonical_json",
    "canonical_json_bytes",
    "canonicalize_wire_event_v1",
    "read_project_a_event",
    "semantic_evidence_projection",
    "validate_canonical_event_v1",
    "validate_contract",
    "validate_legacy_event_v0_2",
    "validate_wire_event_v1",
]
