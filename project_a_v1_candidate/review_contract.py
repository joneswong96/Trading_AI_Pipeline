"""Offline-only Baseline review semantics, separated from entry permission."""
from __future__ import annotations
from collections.abc import Mapping

SETUP_RECOMMENDATIONS = frozenset(("IGNORE", "WATCH — ENTRY NOT YET PERMITTED", "INSUFFICIENT EVIDENCE"))

DEFECT_TRACE = {
    "D01": ("CONFIRMED", "old candidate hard-coded WATCH", "evidence-driven separate setup recommendation"),
    "D02": ("CONFIRMED", "missing fields previously still rendered WATCH", "INSUFFICIENT EVIDENCE semantic"),
    "D03": ("CONFIRMED", "E1 gate conflated with attention", "setup_recommendation separated from entry_permission"),
    "D04": ("CONFIRMED", "ASK was not typed", "level side is retained as level metadata; no trade direction inferred"),
    "D05": ("CONFIRMED", "PRIME had no analyst authority", "producer grade remains metadata, not a support reason"),
    "D06": ("CONFIRMED", "raw distance could become support", "identity continuity check gates all distance use"),
    "D07": ("PARTIALLY PRESENT", "R4 has current/previous histogram only", "emit direction/change only when paired series exist"),
    "D08": ("PARTIALLY PRESENT", "R4 has one expansion context, not full path", "one-bar context cannot prove reaction"),
    "D09": ("CONFIRMED", "DXY close/current labels were not distinguished", "raw output retains both field names and bar state"),
    "D10": ("CONFIRMED", "old output omitted alignment", "event/capture/quote times and offsets emitted"),
    "D11": ("CONFIRMED", "old overlap was narrow", "new contract requires source identity before overlap"),
    "D12": ("CONFIRMED", "numeric equality alone was MATCH", "identity continuity is required before assessment"),
    "D13": ("CONFIRMED", "composite unavailable hid field gaps", "field_status is emitted per read field"),
    "D14": ("CONFIRMED", "five artifacts were not mapped to panes", "coverage map records 5 artifacts / 9 panes"),
    "D15": ("CONFIRMED", "fixture provenance/hashes absent", "manifest, plan and image hashes emitted"),
    "D16": ("CONFIRMED", "raw output was not reproducible", "schema, ids, hashes, plan version and reason codes emitted"),
    "D17": ("CONFIRMED", "fixture presentation looked live", "simulation disclaimer and no-live wording required"),
    "D18": ("CONFIRMED", "safety mixed with market reasons", "pixel_safety is a separate section"),
    "D19": ("CONFIRMED", "preview omitted identity/data quality", "preview includes Case, symbol, level, time, quality and reasons"),
    "D20": ("CONFIRMED", "confidence/probability conflated", "completeness, confidence and uncalibrated probability separated"),
}


def assess_baseline(*, identity_coherent: bool, pixels_safe: bool, mcp_complete: bool,
                    required_fields_complete: bool, conflicts: bool) -> dict[str, object]:
    """Classify validity before any market or E1 state is considered."""
    evidence_failures = []
    if not identity_coherent:
        evidence_failures.append("LEVEL_PRICE_CAPTURE_PRICE_DISCONTINUITY")
    if conflicts:
        evidence_failures.append("SOURCE_CONFLICT_PRESENT")
    if evidence_failures:
        return {
            "schema": "project_a.baseline_review/1.1", "evidence_status": "EVIDENCE_INVALID",
            "capture_safety": "NOT_ASSESSED", "runtime_capability": "NOT_ASSESSED",
            "market_analysis": "NOT_ISSUED", "setup_recommendation": "NOT_APPLICABLE",
            "entry_permission": "NOT_PERMITTED", "e1_gate": "NOT_APPLICABLE",
            "case_action": "TECHNICAL_REVIEW_ONLY", "evidence_reason_codes": evidence_failures,
            "uncalibrated_probability_status": "NOT_EMITTED_NOT_CALIBRATED",
        }
    capability_gaps = []
    if not pixels_safe:
        capability_gaps.append("PIXEL_SAFETY_NOT_PROVEN")
    if not mcp_complete:
        capability_gaps.append("MCP_STRUCTURED_BRANCH_UNAVAILABLE")
    if not required_fields_complete:
        capability_gaps.append("REQUIRED_FIELD_LEVEL_EVIDENCE_INCOMPLETE")
    recommendation = "INSUFFICIENT EVIDENCE" if capability_gaps else "WATCH — ENTRY NOT YET PERMITTED"
    return {
        "schema": "project_a.baseline_review/1.1", "evidence_status": "EVIDENCE_VALID",
        "capture_safety": "NOT_PROVEN" if not pixels_safe else "SAFE",
        "runtime_capability": "INCOMPLETE" if not mcp_complete else "AVAILABLE",
        "market_analysis": "ISSUED", "evidence_completeness": "INCOMPLETE" if capability_gaps else "COMPLETE",
        "analysis_confidence": "LOW" if capability_gaps else "REVIEW_REQUIRED",
        "setup_recommendation": recommendation,
        "entry_permission": "NOT_PERMITTED",
        "e1_gate": "E1_REQUIRED", "case_action": "BASELINE_REVIEW",
        "uncalibrated_probability_status": "NOT_EMITTED_NOT_CALIBRATED",
        "capability_reason_codes": capability_gaps,
    }
