"""Frozen Project A contract registry and validation helpers.

The Session-2/3 wire-event model (``contracts.event_v1``) and the wire / analysis
/ verdict / thesis schemas — the legacy SNR/wire ontology — were retired in the 5B-R5
ontology retirement; git history preserves them. Only the current Project A Grade
contract and the generic canonical-JSON / validation helpers remain.
"""

from .registry import PROJECT_A_GRADE_SCHEMA_V1, PROJECT_A_GRADE_SCHEMA_V2
from .validation import ContractError, canonical_json, canonical_json_bytes, validate_contract

__all__ = [
    "ContractError",
    "PROJECT_A_GRADE_SCHEMA_V1",
    "PROJECT_A_GRADE_SCHEMA_V2",
    "canonical_json",
    "canonical_json_bytes",
    "validate_contract",
]
