# Project A V1.1 implementation plan

Status: **OWNER-APPROVED DESIGN / IMPLEMENTATION IN PROGRESS / NOT OPERATING**

This plan incorporates the Owner decisions recorded on 2026-07-30. It does not
claim that runtime integration, validation, or operation is complete.

## Product boundary

Project A is XAUUSD decision support. A canonical Liquidity touch creates a
durable Case; AI explains a LONG or SHORT hypothesis, monitors post-touch E1
changes, notifies Jones, and records Jones's final `ENTERED` or `SKIPPED`
decision. It does not place or manage broker orders.

Pine Script is conceptual reference only. Runtime implementation does not copy,
execute, or depend on the supplied Pine source.

## Evidence roles

- Liquidity Levels is the only SNR/AOI and Case-location authority.
- Expansion and price action describe displacement, rejection, break, and
  continuation quality.
- 1m/15s/5s MACD Confidence describes short-term momentum; volume only modifies
  an existing directional reading.
- 6TF MACD Flow describes higher-timeframe alignment, weakening, and conflict.
- Renko E1/E2/Main/Sniper events are distinct incremental evidence, not one
  combined vote. A distinct E1 queues review.
- DXY is optional supporting or opposing context. Its absence must not stop an
  otherwise valid XAU analysis.
- Structure defines hypothetical risk after an executable E1; it does not choose
  trade direction.

## Delivery sequence

### 1. Pure owner policy

State: **implemented and unit-tested, not runtime-wired**.

- Fixed Case grouping window: first LIQ touch plus 600 seconds.
- Retouches do not reset the clock.
- A later touch creates a new generation and marks the previous Case
  `SUPERSEDED` for future E1 projection.
- No normal `IGNORE` recommendation.
- Sol baseline, Terra incremental, bounded Sol re-review on direction reversal,
  source conflict, or invalid evidence.
- Per-material-E1 hypothetical entry, structure stop, 1R target, 24-hour expiry,
  and finest-bar outcome rules.

### 2. Durable Case V2 integration

State: **implemented and regression-tested on isolated temporary databases;
not deployed or operating**.

- Add an explicit, rollback-documented schema migration; do not mutate the
  historical `storage/project_a.db`.
- Persist `SUPERSEDED` independently from Jones's `ENTERED`/`SKIPPED` decision.
- Apply the 600-second grouping rule transactionally at the LIQ ingest/store
  boundary.
- Stop new E1 projection to superseded Cases while preserving their full
  append-only history and existing hypothetical outcome tracking.
- Prove exact-boundary, duplicate, restart, concurrent-level, and replay
  behavior with tests.

### 3. Evidence integration

- Keep immutable canonical LIQ facts as the numeric level authority.
- Use the existing 9333 fixed capture for approved screenshot evidence.
- Integrate `vendor/tradingview-mcp` as the controlled 9222 structured branch
  with an exact target registry for required XAU timeframes and optional DXY.
- Preserve both sources and provenance for overlapping values. Record
  `MATCH`, `CONFLICT`, or `UNAVAILABLE`; never average or silently substitute.
- Optional-source failures continue with an explicit unavailable status.
  Required evidence failures use bounded retry and then
  `INSUFFICIENT_EVIDENCE`/`WAIT`.

### 4. Sol/Terra analysis contract

- Replace the current single generic Grade contract with a versioned Project A
  analysis result that separates evidence validity, direction hypothesis,
  rejection/break scenario, supporting evidence, opposing evidence,
  invalidation, entry readiness, and uncalibrated AI confidence.
- Route `LIQ_BASELINE` to Sol.
- Route ordinary `E1_DELTA` to Terra with immutable baseline plus bounded Story
  Memory and explicit `what_changed`.
- Escalate once to Sol when Terra proposes a direction reversal or encounters
  source conflict/invalid evidence. No recursive handoff.
- Every valid LIQ Case receives analysis. Missing optional evidence never
  becomes `IGNORE`.

### 5. Durable notifications and Jones decisions

- Add a transactional outbox with idempotency per Case, E1, and destination.
- Send one concise baseline Telegram message and one message for each material
  E1 change.
- Label confidence as `AI ESTIMATE ONLY — NOT A CALIBRATED WIN RATE` and show
  the selected direction's `LONG WIN%` or `SHORT WIN%`.
- Accept only Case-bound Jones `ENTERED` or `SKIPPED` decisions.
- Write the approved Notion Call Log independently; Telegram or Notion failure
  must not roll back Case analysis or stop unrelated Cases.

### 6. Hypothetical outcome service

- One independent candidate per material executable E1, locked at its confirmed
  bar close.
- LONG uses the latest confirmed swing low below entry; SHORT uses the latest
  confirmed swing high above entry.
- Without valid structure, record `WAIT_STRUCTURE` and create no invented 1R
  trade.
- TP is exactly 1R. Track for 24 hours from entry.
- Use the finest available ordered bars: TP first is `WIN`, SL first is `LOSE`,
  unresolved is `EXPIRED`, and same-smallest-bar double touch is `AMBIGUOUS`.
- Continue existing outcome tracking after a Case is superseded or Jones has
  made a decision.

### 7. Shadow vertical slice and release evidence

- Replay deterministic fixtures first.
- Run one bounded natural LIQ baseline through capture, Sol analysis, durable
  persistence, Telegram, and Notion Call Log.
- Run at least one distinct E1 through Terra incremental analysis and
  hypothetical tracking.
- Prove restart/idempotency, optional-source failure, provider timeout,
  notification retry, source conflict, and no-order boundaries.
- Only fresh evidence may support `INTEGRATED`, `VALIDATED`, or `OPERATING`
  claims.

## Explicit non-goals

- No MT5 or broker connection.
- No order placement or trade management.
- No separate HPA/SNR model.
- No Pine-code dependency.
- No fabricated evidence, silent fallback, or uncalibrated probability presented
  as historical win rate.
