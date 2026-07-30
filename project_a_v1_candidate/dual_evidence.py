"""Strict binding between fixed 9333 pixels/numerics and future MCP numerics."""
from __future__ import annotations
from collections.abc import Mapping

SCHEMA = "project_a.dual_evidence/1.1"
FORBIDDEN_KEYS = frozenset(("auth", "authorization", "token", "password", "secret", "cookie"))
BASELINE_ROLES = frozenset(("xau_1m", "xau_5m", "xau_15m", "xau_30m", "xau_4h", "xau_d", "xau_w", "dxy_15m", "xau_5s"))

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
    targets = mcp.get("targets")
    if not isinstance(targets, list) or not targets:
        raise ValueError("MCP structured branch needs explicit targets")
    roles = set()
    for target in targets:
        if not isinstance(target, Mapping):
            raise ValueError("MCP target is invalid")
        for field in ("target_id", "layout_id", "symbol", "feed", "timeframe", "chart_type", "role", "field_status", "fields"):
            if field not in target:
                raise ValueError(f"MCP target missing {field}")
        if target["role"] in roles:
            raise ValueError("MCP target roles must be unique")
        roles.add(target["role"])
        if target["field_status"] not in ("PRESENT", "PARTIAL", "UNAVAILABLE"):
            raise ValueError("MCP target field status is invalid")
    if not {"xau_5m", "dxy_15m", "xau_5s"}.issubset(roles):
        raise ValueError("MCP branch must include XAU 5m, DXY 15m and XAU 5s")


def overlapping_field_report(bundle: Mapping[str, object]) -> list[dict[str, object]]:
    """Preserve agreement/conflict; never select or average a source value."""
    validate_bundle(bundle)
    fixed = bundle["fixed_9333"]
    fixed_fields = fixed.get("fields", {})
    report: list[dict[str, object]] = []
    for target in bundle["mcp_9222"]["targets"]:
        for field, mcp_value in target["fields"].items():
            fixed_name = f"{target['role']}_{field}"
            if fixed_name in fixed_fields:
                fixed_value = fixed_fields[fixed_name]
                report.append({"role": target["role"], "field": field,
                               "fixed_9333": fixed_value, "mcp_9222": mcp_value,
                               "status": "MATCH" if fixed_value == mcp_value else "CONFLICT"})
    return report


def compare_overlapping_fields(fixed_9333: Mapping[str, object], mcp_9222: Mapping[str, object]) -> list[dict[str, object]]:
    """Return both observations, including absence; never choose a replacement value."""
    _reject_secrets(fixed_9333)
    _reject_secrets(mcp_9222)
    report = []
    for field in sorted(set(fixed_9333) | set(mcp_9222)):
        left, right = fixed_9333.get(field), mcp_9222.get(field)
        status = "UNAVAILABLE" if field not in fixed_9333 or field not in mcp_9222 else ("MATCH" if left == right else "CONFLICT")
        report.append({"field": field, "fixed_9333": left, "mcp_9222": right, "status": status})
    return report
