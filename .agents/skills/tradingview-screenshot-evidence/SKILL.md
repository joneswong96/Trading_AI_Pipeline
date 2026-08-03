---
name: tradingview-screenshot-evidence
description: Validate TradingView screenshots as read-only visual context for controlled market analysis. Use when cross-checking chart identity, visible time, and price context or classifying stale/mismatched screenshots; never use screenshots to replace MCP numeric authority or to mutate charts, alerts, layouts, orders, or broker state.
---

# TradingView screenshot evidence

Use screenshots as visual context, never as a numeric source. Read [references/validation_examples.md](references/validation_examples.md) for reusable classifications.

1. Require a read-only artifact and its immutable hash/receipt. Do not request or perform navigation, layout/study changes, alert edits, screenshots of unrelated targets, orders, or broker actions.
2. Obtain the caller-supplied or profile-pinned identity first. Cross-check visible chart identity against its bound request: exact target/layout identity, symbol, feed, and intended timeframe; never substitute a hard-coded market.
3. Require pre-render and post-render attestations tied to the same target/layout before calling a frame fresh. Classify `ATTESTED` only when both pass and the frame is within the supplied window; classify `UNVERIFIED` when either attestation is absent or cannot bind the rendered frame. A receipt `captured_at` alone never proves visual freshness. Use `STALE` for expired attested timing and `MISMATCH` for identity disagreement.
4. Report visual observations conservatively: study presence, structure, touch reaction, or unavailable/occluded regions. Do not OCR/infer a price into a numeric trading fact.
5. State the result as `ATTESTED`, `UNVERIFIED`, `STALE`, `MISMATCH`, or `INVALID`, and preserve the reason plus artifact identity.

A screenshot may support or oppose an analysis narrative, but it never overrides MCP numeric evidence, immutable LIQ facts, or deterministic safety gates.
