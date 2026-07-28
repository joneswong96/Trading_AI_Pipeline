"""Versioned evidence-capability status and the fail-closed result gate.

The current Product contract classifies bounded 1m MACD and Expansion context
as optional/future evidence. They remain explicitly absent when the approved
mixed layout cannot provide them; they are not treated as a mandatory source
or silently substituted from a volume pane. This module reserves the same
fail-closed mechanism for genuinely required capabilities if one is added by a
future Product contract.

Nothing here fabricates, estimates, or substitutes the missing values, and
nothing falls back to the 1m volume-candle visual pane, port 4999, or another
layout.
"""
from __future__ import annotations

from typing import Iterable, Mapping


# Versioned migration from Prompt 5's self-imposed mandatory 1m gate. The
# historical hashes and evidence remain unchanged; only the active capability
# classification changes to match the current Product contract.
CAPABILITY_CONTRACT_VERSION = "project_a.evidence_capability/1.1"

# Only capabilities in this map can degrade the active result gate.
REQUIRED_CAPABILITY_READ_IDS: dict[str, str] = {}

# These reads remain explicit optional/future evidence. Their absence is
# reported for audit but cannot make the current Case path degraded.
OPTIONAL_CAPABILITY_READ_IDS: dict[str, str] = {
    "MACD_1M_NUMERIC": "read_9333_xau_macd_1m",
    "EXP_1M_NUMERIC": "read_9333_xau_expansion_context_1m",
}
PENDING_SOURCE = "OPTIONAL_FUTURE_1M_NUMERIC_CONTEXT"

def evidence_capabilities(present_read_ids: Iterable[str]) -> dict[str, object]:
    """Classify capability readiness from the read ids actually present."""
    present = set(present_read_ids or ())
    missing = sorted(cap for cap, read_id in REQUIRED_CAPABILITY_READ_IDS.items() if read_id not in present)
    optional_missing = sorted(
        cap for cap, read_id in OPTIONAL_CAPABILITY_READ_IDS.items() if read_id not in present
    )
    return {
        "degraded": bool(missing),
        "evidence_status": "DEGRADED_EVIDENCE" if missing else "COMPLETE_EVIDENCE",
        "missing_capabilities": missing,
        "present_capabilities": sorted(cap for cap in REQUIRED_CAPABILITY_READ_IDS if cap not in missing),
        "optional_missing_capabilities": optional_missing,
        "optional_future_capabilities": sorted(OPTIONAL_CAPABILITY_READ_IDS),
        "pending_source": PENDING_SOURCE if optional_missing else None,
        "contract_version": CAPABILITY_CONTRACT_VERSION,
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
    if effective_decision == "IN":
        effective_decision = "WAIT"
    if missing:
        reasons.append(
            "required capability missing: Entry Decision blocked to WAIT; "
            "Opportunity Grade is preserved"
        )
    debt = [f"{cap} supporting-evidence debt" for cap in missing]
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
