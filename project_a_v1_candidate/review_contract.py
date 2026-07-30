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
    """Classify attention independently from the permanent E1 entry gate."""
    failures = []
    if not identity_coherent:
        failures.append("LEVEL_PRICE_CAPTURE_PRICE_DISCONTINUITY")
    if not pixels_safe:
        failures.append("PIXEL_SAFETY_NOT_PROVEN")
    if not mcp_complete:
        failures.append("MCP_STRUCTURED_BRANCH_UNAVAILABLE")
    if not required_fields_complete:
        failures.append("REQUIRED_FIELD_LEVEL_EVIDENCE_INCOMPLETE")
    if conflicts:
        failures.append("SOURCE_CONFLICT_PRESENT")
    recommendation = "INSUFFICIENT EVIDENCE" if failures else "WATCH — ENTRY NOT YET PERMITTED"
    return {
        "schema": "project_a.baseline_review/1.0",
        "evidence_completeness": "INCOMPLETE" if failures else "COMPLETE",
        "analysis_confidence": "LOW" if failures else "REVIEW_REQUIRED",
        "setup_recommendation": recommendation,
        "entry_permission": "NOT_PERMITTED",
        "entry_gate": "E1_REQUIRED",
        "uncalibrated_probability_status": "NOT_EMITTED_NOT_CALIBRATED",
        "reason_codes": failures,
    }
