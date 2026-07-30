"""Strict binding between fixed 9333 pixels/numerics and future MCP numerics."""
from __future__ import annotations
from collections.abc import Mapping

SCHEMA = "project_a.dual_evidence/1.0"
FORBIDDEN_KEYS = frozenset(("auth", "authorization", "token", "password", "secret", "cookie"))

def _reject_secrets(value: object) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            if str(key).lower() in FORBIDDEN_KEYS:
                raise ValueError("credential-shaped field is forbidden")
            _reject_secrets(nested)
    elif isinstance(value, list):
        for nested in value:
            _reject_secrets(nested)

def validate_bundle(bundle: Mapping[str, object]) -> None:
    _reject_secrets(bundle)
    if bundle.get("schema") != SCHEMA:
        raise ValueError("dual evidence schema is unsupported")
    case, capture = bundle.get("case"), bundle.get("capture")
    fixed, mcp = bundle.get("fixed_9333"), bundle.get("mcp_9222")
    if not all(isinstance(v, Mapping) for v in (case, capture, fixed, mcp)):
        raise ValueError("case, capture, fixed_9333 and mcp_9222 are required")
    if not isinstance(case.get("case_id"), str) or not isinstance(case.get("canonical_event_id"), str):
        raise ValueError("case identity is required")
    capture_id = capture.get("capture_id")
    if not isinstance(capture_id, str) or not capture_id:
        raise ValueError("capture.capture_id is required")
    for source in (fixed, mcp):
        if source.get("case_id") != case["case_id"] or source.get("capture_id") != capture_id:
            raise ValueError("evidence binding mismatch")
        if source.get("field_status") != "PRESENT":
            raise ValueError("required structured evidence is unavailable")
    target = mcp.get("target")
    if not isinstance(target, Mapping) or target.get("role") != "dxy_1m" or target.get("timeframe") != "1m":
        raise ValueError("MCP source must be explicitly bound to DXY 1m")
