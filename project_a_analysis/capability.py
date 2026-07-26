"""Deterministic evidence-capability status and the degraded-evidence result gate.

While the dedicated 1m ``standard_candles`` numeric source is
``PENDING_DEDICATED_1M_NUMERIC_SOURCE`` (see docs/project_a/
PENDING_1M_NUMERIC_SOURCE_V1.md), confirmed closed-bar MACD 1m and EXP 1m numeric
reads are not obtainable. Every analysis is therefore produced from bounded,
*degraded* evidence. This module makes that fact explicit and blocks an unsafe
entry decision without silently changing the analyst's Opportunity Grade.

Nothing here fabricates, estimates, or substitutes the missing values, and
nothing falls back to the 1m volume-candle visual pane, port 4999, or another
layout.
"""
from __future__ import annotations

from typing import Iterable, Mapping


# Capability -> the structured read that would satisfy it. Presence of the read
# id in a capture plan is the only thing that makes a capability available.
CAPABILITY_READ_IDS: dict[str, str] = {
    "MACD_1M_NUMERIC": "read_9333_xau_macd_1m",
    "EXP_1M_NUMERIC": "read_9333_xau_expansion_context_1m",
}
PENDING_1M_CAPABILITIES: tuple[str, ...] = tuple(sorted(CAPABILITY_READ_IDS))
PENDING_SOURCE = "PENDING_DEDICATED_1M_NUMERIC_SOURCE"

def evidence_capabilities(present_read_ids: Iterable[str]) -> dict[str, object]:
    """Classify capability readiness from the read ids actually present."""
    present = set(present_read_ids or ())
    missing = sorted(cap for cap, read_id in CAPABILITY_READ_IDS.items() if read_id not in present)
    return {
        "degraded": bool(missing),
        "evidence_status": "DEGRADED_EVIDENCE" if missing else "COMPLETE_EVIDENCE",
        "missing_capabilities": missing,
        "present_capabilities": sorted(cap for cap in CAPABILITY_READ_IDS if cap not in missing),
        "pending_source": PENDING_SOURCE if missing else None,
    }


def degraded_evidence_gate(
    grade: Mapping[str, object], capabilities: Mapping[str, object]
) -> dict[str, object]:
    """Fail closed on entry while preserving the canonical Opportunity Grade."""
    raw_grade = str(grade.get("grade"))
    raw_decision = str(grade.get("entry_decision"))
    if not capabilities.get("degraded"):
        return {
            "capped": False,
            "evidence_status": "COMPLETE_EVIDENCE",
            "effective_grade": raw_grade,
            "effective_entry_decision": raw_decision,
            "raw_grade": raw_grade,
            "raw_entry_decision": raw_decision,
            "missing_capabilities": [],
            "supporting_evidence_debt": [],
            "cap_reason": None,
            "pending_source": None,
        }
    missing = list(capabilities.get("missing_capabilities") or ())
    effective_grade = raw_grade
    effective_decision = raw_decision
    reasons: list[str] = []
    if "MACD_1M_NUMERIC" in missing:
        if effective_decision == "IN":
            effective_decision = "WAIT"
        reasons.append(
            "MACD_1M_NUMERIC missing (PENDING_DEDICATED_1M_NUMERIC_SOURCE): "
            "Entry Decision blocked to WAIT; Opportunity Grade is preserved"
        )
    debt = ["EXP_1M_NUMERIC supporting-evidence debt"] if "EXP_1M_NUMERIC" in missing else []
    return {
        "capped": effective_decision != raw_decision,
        "evidence_status": "DEGRADED_EVIDENCE",
        "effective_grade": effective_grade,
        "effective_entry_decision": effective_decision,
        "raw_grade": raw_grade,
        "raw_entry_decision": raw_decision,
        "missing_capabilities": missing,
        "supporting_evidence_debt": debt,
        "cap_reason": "; ".join(reasons) if reasons else None,
        "pending_source": PENDING_SOURCE,
    }
