"""Isolated CONTROLLED_CANARY tooling for Project A vertical-slice truth proof.

This package exists only to prove, in a fully isolated sandbox, that the current
branch contains a real working deep pipeline (ingress -> Case -> job -> real
read-only MCP capture from production Chrome 9333 -> deterministic review ->
materialised Story State). It is never imported by the production webhook,
capture service, or analysis worker, so its synthetic ingress and deterministic
reviewer are unreachable in ordinary runtime mode.

Every artifact it produces is CONTROLLED_CANARY / NOT_NATURAL_MARKET_EVIDENCE and
must never be copied into a production/runtime database.
"""

CANARY_LABELS = (
    "CONTROLLED_CANARY",
    "NOT_NATURAL_MARKET_EVIDENCE",
    "NOT_RELEASE_ACCEPTANCE",
    "PROVIDER_NETWORK_DISABLED",
    "OUTPUTS_DISABLED",
    "BROKER_DISABLED",
    "ORDER_PLACEMENT_DISABLED",
)


def canary_label_block() -> dict:
    """Return the mandatory canary label set for every canary document."""
    return {"canary_labels": list(CANARY_LABELS)}
