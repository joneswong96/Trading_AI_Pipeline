"""Deterministic CONTROLLED_CANARY reviewer — never calls a network provider.

This reviewer is injected only through the Python library API
(``AnalysisWorker(provider=DeterministicCanaryReviewer())``). The production
worker entry point (``python -m project_a_analysis.worker``) always constructs
``OpenAIResponsesProvider`` instead, so this deterministic reviewer is impossible
to select in ordinary runtime mode.

It returns an intentionally strong Opportunity Grade (A). Baseline remains WAIT
because E1 is mandatory; E1's proposed IN is fail-closed to WAIT while required
1m numeric evidence is unavailable. No OpenAI,
Telegram, Notion, MT5, broker, or order call ever occurs.
"""
from __future__ import annotations

import hashlib
from typing import Any

from contracts import canonical_json
from project_a.product_contract import BASELINE_ENTRY_GATE, E1_ENTRY_GATE, trajectory_template
from project_a_analysis.provider import ProviderResponse


class DeterministicCanaryReviewer:
    enabled = True
    model = "canary-deterministic-reviewer/1.0"

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.network_calls = 0  # must always remain 0

    def _grade(self, job: dict[str, Any]) -> dict[str, Any]:
        return {
            "story_id": job["story_id"],
            "analysis_id": job["analysis_id"],
            "parent_analysis_id": job["parent_analysis_id"],
            "stage": job["stage"],
            "e1_count": job["e1_count"],
            "expected_direction": "SHORT",
            "setup_hypothesis": "REJECTION",
            # Opportunity Grade is independent of Entry Decision.
            "grade": "A",
            "probability_band": "VERY_HIGH",
            "entry_gate": BASELINE_ENTRY_GATE if job["stage"] == "LIQ_BASELINE" else E1_ENTRY_GATE,
            "entry_decision": "WAIT" if job["stage"] == "LIQ_BASELINE" else "IN",
            "analysis_status": "COMPLETE",
            "supporting_evidence": ["CONTROLLED_CANARY deterministic reviewer evidence"],
            "opposing_evidence": ["CONTROLLED_CANARY: MACD 1m / EXP 1m numeric evidence pending"],
            "material_changes": ["canary baseline"] if job["stage"] == "LIQ_BASELINE" else ["canary E1 delta"],
            "what_changed": [] if job["stage"] == "LIQ_BASELINE" else ["canary E1 delta"],
            "inherited_thesis": "CONTROLLED_CANARY XAUUSD liquidity interaction under review",
            "invalidation": "CONTROLLED_CANARY invalidation beyond the tracked liquidity level",
            "confidence": 0.9,
            "evidence_freshness": "FRESH",
            "trajectory": trajectory_template(),
            "rationale": "CONTROLLED_CANARY NOT_NATURAL_MARKET_EVIDENCE PROVIDER_NETWORK_DISABLED: "
                         "deterministic reviewer, no network provider was called.",
        }

    def invoke(self, *, job: dict[str, Any], evidence: Any, client_request_id: str,
               idempotency_key: str) -> ProviderResponse:
        # No network. Record the call for canary evidence; never contact a provider.
        self.calls.append({"analysis_id": job["analysis_id"], "stage": job["stage"],
                           "e1_count": job["e1_count"]})
        grade = self._grade(job)
        raw_sha = hashlib.sha256(canonical_json(grade).encode("utf-8")).hexdigest()
        return ProviderResponse(
            grade,
            f"canary_resp_{job['analysis_id'][-12:]}",
            "CANARY_DETERMINISTIC_NO_NETWORK",
            client_request_id,
            self.model,
            raw_sha,
        )
