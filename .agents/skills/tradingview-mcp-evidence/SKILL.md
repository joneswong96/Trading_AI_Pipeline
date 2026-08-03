---
name: tradingview-mcp-evidence
description: Validate read-only TradingView MCP structured numeric evidence for Project A or similarly controlled market-review flows. Use when checking exact target, symbol, feed, timeframe, freshness, source conflicts, or numeric evidence provenance before an analysis; never use it to mutate a chart, alert, layout, order, or broker state.
---

# TradingView MCP numeric evidence

Treat MCP structured reads as numeric authority only after identity and freshness validation. Read [references/validation_examples.md](references/validation_examples.md) for reusable pass/fail fixtures.

1. Require a declared read-only operation. Refuse any requested chart, layout, study, alert, browser, broker, or order mutation.
2. Obtain the caller-supplied or profile-pinned identity first: exact target binding, symbol, feed, timeframe, read kind, and confirmed/closed-bar requirements. Verify every result against that identity; never substitute a hard-coded market.
3. Validate observed and source times against the caller's freshness window. Label missing, future, malformed, or stale data `STALE`/`INVALID`; do not infer values.
4. Preserve provenance. Treat immutable canonical LIQ facts as sole numeric level authority only when the selected profile explicitly declares that authority; otherwise follow the profile's declared numeric authority. A TradingView study may only confirm exact-study presence where the profile says so.
5. Compare overlapping 9222/9333 fields when supplied. Mark disagreement `CONFLICT`; neither source silently overrides the other.
6. Return a compact evidence decision: `VALID`, `STALE`, `MISMATCH`, `CONFLICT`, or `INVALID`, with field-level reasons and no trade/order recommendation.

Never convert visual evidence into numeric facts. Escalate ambiguity to the deterministic safety gate; do not repair it with model inference.
