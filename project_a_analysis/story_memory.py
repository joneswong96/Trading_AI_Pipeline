"""Deterministic, scalable continuous Story Memory for provider requests.

The earlier implementation hard-stopped a Case at 128 analyses. That converted a
long-running Story into an operational failure and risked dropping history. This
module replaces that with a deterministic representation that:

* keeps every immutable analysis represented (nothing silently dropped);
* carries a complete lightweight chain manifest (every E1 count + analysis
  identity + Opportunity Grade/Entry Decision);
* carries every material-change / opposing-evidence / invalidation transition in
  reproducible per-Case segments with stable content hashes;
* keeps recent analyses in full detail, byte-budget permitting;
* fails closed *only* if even the canonical compact representation exceeds a hard
  safety limit — recording the reason and preserving the Case, never REJECTing.

Everything is a pure function of the ordered immutable analyses, so segment
hashes and byte sizes are stable across restart/replay. No LLM summary is
trusted as canonical, and no image bytes are ever included.
"""
from __future__ import annotations

import hashlib
from typing import Any, Mapping, Sequence

from contracts import canonical_json


SEGMENT_SIZE = 32
RECENT_DETAIL_STEPS: tuple[int, ...] = (24, 12, 6, 0)
SOFT_LIMIT_BYTES = 262_144       # 256 KiB target for the assembled memory
HARD_LIMIT_BYTES = 4_194_304     # 4 MiB fail-closed ceiling for the compact form


def _sha(document: Any) -> str:
    return hashlib.sha256(canonical_json(document).encode("utf-8")).hexdigest()


def _canonical_bytes(document: Any) -> int:
    return len(canonical_json(document).encode("utf-8"))


def _manifest_entry(analysis: Mapping[str, Any]) -> dict[str, Any]:
    grade = analysis["grade"]
    return {
        "e1_count": analysis["e1_count"],
        "analysis_id": analysis["analysis_id"],
        "parent_analysis_id": analysis["parent_analysis_id"],
        "stage": analysis["stage"],
        "grade": grade.get("grade"),
        "entry_decision": grade.get("entry_decision"),
        "expected_direction": grade.get("expected_direction"),
        "material_change_count": len(grade.get("material_changes") or []),
        "has_invalidation": bool(grade.get("invalidation")),
    }


def _segment_entry(analysis: Mapping[str, Any]) -> dict[str, Any]:
    grade = analysis["grade"]
    return {
        "e1_count": analysis["e1_count"],
        "analysis_id": analysis["analysis_id"],
        "parent_analysis_id": analysis["parent_analysis_id"],
        "stage": analysis["stage"],
        "expected_direction": grade.get("expected_direction"),
        "grade": grade.get("grade"),
        "entry_decision": grade.get("entry_decision"),
        "material_changes": list(grade.get("material_changes") or []),
        "opposing_evidence": list(grade.get("opposing_evidence") or []),
        "invalidation": grade.get("invalidation"),
        "grade_sha256": analysis["grade_sha256"],
    }


def _detailed_summary(analysis: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "analysis_id": analysis["analysis_id"],
        "parent_analysis_id": analysis["parent_analysis_id"],
        "stage": analysis["stage"],
        "e1_count": analysis["e1_count"],
        "completed_at": analysis["completed_at"],
        "grade": analysis["grade"],
    }


def _segments(older: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    segments: list[dict[str, Any]] = []
    for index in range(0, len(older), SEGMENT_SIZE):
        block = older[index : index + SEGMENT_SIZE]
        entries = [_segment_entry(item) for item in block]
        segments.append({
            "segment_index": index // SEGMENT_SIZE,
            "e1_count_range": [block[0]["e1_count"], block[-1]["e1_count"]],
            "count": len(block),
            "entries": entries,
            "segment_sha256": _sha(entries),
        })
    return segments


def build_story_memory(
    *,
    story: Mapping[str, Any] | None,
    latest_state: Mapping[str, Any] | None,
    analyses: Sequence[Mapping[str, Any]],
    soft_limit_bytes: int = SOFT_LIMIT_BYTES,
    hard_limit_bytes: int = HARD_LIMIT_BYTES,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return ``(memory, health)`` for one Case's Story chain.

    ``analyses`` must be ordered ascending by ``(e1_count, completed_at)`` and are
    scoped to a single Story, so nothing leaks across Cases. ``memory`` is the
    provider-facing representation; ``health`` records the compaction outcome.
    """
    ordered = list(analyses)
    manifest = [_manifest_entry(item) for item in ordered]
    base: dict[str, Any] = {
        "story": dict(story) if story else None,
        "latest_materialised_state": dict(latest_state) if latest_state else None,
        "chain_manifest": manifest,
        "analysis_count": len(ordered),
    }

    def assemble(recent_detail: int) -> dict[str, Any]:
        split = len(ordered) - recent_detail if recent_detail else len(ordered)
        older = ordered[:split]
        recent = ordered[split:]
        memory = dict(base)
        memory["segments"] = _segments(older)
        memory["prior_analysis_summaries"] = [_detailed_summary(item) for item in recent]
        return memory

    # Prefer the most detail that fits under the soft target; fall back through
    # deterministic steps; the last step (0) is the canonical compact form.
    chosen_detail = 0
    chosen: dict[str, Any] | None = None
    for recent_detail in RECENT_DETAIL_STEPS:
        candidate = assemble(min(recent_detail, len(ordered)))
        size = _canonical_bytes(candidate)
        if size <= soft_limit_bytes:
            chosen_detail, chosen = min(recent_detail, len(ordered)), candidate
            break
    if chosen is None:
        chosen_detail, chosen = 0, assemble(0)  # canonical compact representation

    canonical_bytes = _canonical_bytes(chosen)
    if canonical_bytes > hard_limit_bytes:
        # Fail closed: preserve the Case, record the reason, never REJECT.
        memory = {
            **base,
            "segments": [],
            "prior_analysis_summaries": [],
            "memory_status": {
                "status": "COMPACTION_LIMIT_EXCEEDED",
                "analysis_count": len(ordered),
                "canonical_bytes": canonical_bytes,
                "hard_limit_bytes": hard_limit_bytes,
                "complete_chain_manifest": True,
                "detail": "canonical compact Story Memory exceeds the hard safety limit; "
                          "Case preserved for later recovery",
            },
        }
        health = {
            "status": "COMPACTION_LIMIT_EXCEEDED",
            "analysis_count": len(ordered),
            "canonical_bytes": canonical_bytes,
            "recent_detail": 0,
        }
        return memory, health

    chosen["memory_status"] = {
        "status": "OK",
        "analysis_count": len(ordered),
        "canonical_bytes": canonical_bytes,
        "recent_detail": chosen_detail,
        "segment_size": SEGMENT_SIZE,
        "soft_limit_bytes": soft_limit_bytes,
        "hard_limit_bytes": hard_limit_bytes,
        "complete_chain_manifest": True,
    }
    health = {
        "status": "OK",
        "analysis_count": len(ordered),
        "canonical_bytes": canonical_bytes,
        "recent_detail": chosen_detail,
    }
    return chosen, health
