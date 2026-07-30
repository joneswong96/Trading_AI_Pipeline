# Project A Case Contract V1

**Status:** `APPROVED_AUTHORITY_PARTIALLY_IMPLEMENTED`
**Contract:** `project_a.case_contract/1.0`
**Scope:** vocabulary, admission constraints, and required future runtime behavior.

This is the canonical authority for a Project A Case. It does not authorize a
runtime migration, provider request, writer, broker, order, TradingView change,
or production evidence generation.

## Implementation status

Case persistence, deterministic LIQ identity/generation, retouch history,
immutable LIQ baseline bindings, concurrent Case queries, durable Renko
observation/projection, and restart-safe 10-second reorder recovery are
implemented. Operational hardening (Prompt 5) adds: a machine-enforced Python
3.11 floor (see [PYTHON_RUNTIME_POLICY](PYTHON_RUNTIME_POLICY.md)); a
self-driving, bounded, restart-safe quarantine sweep in the provider-disabled
worker loop; a versioned fail-closed gate for genuinely required evidence;
scalable
continuous Story Memory with a complete chain manifest and reproducible per-Case
segments (no 128-analysis hard stop, fail-closed only over a hard byte limit);
and a read-only Case Console with a classified health surface (see
[CASE_CONSOLE](CASE_CONSOLE.md)). Provider/output/broker activation and
deployment are **not** implemented. This branch is **not deployable** and is not
Operating; no external outputs are active and no broker is connected.

## Safety invariants

XAUUSD only; `SHADOW`; `MT5_DEMO`; `live_execution=false`; `order_placed=false`;
provider disabled by default; writers disabled; broker disconnected; no
Telegram/Notion/MT5 output activation; port 4999 is test-only.

## Creation and retouch

Only a valid, confirmed `LIQ_V2` revision `9` `LIQ_TOUCH` from
`ICMARKETS:XAUUSD` on 5m can create a Case. This rule applies at ingress and at
the analysis/store boundary. EXP, MACD, DXY, HTF, Renko, and direct internal
calls cannot bypass it.

Exact or semantic duplicate LIQ evidence creates neither a Case nor a review. A
genuine retouch advances both `touch_count` and source time. V2 persistence is
an additive integration: for the same `level_id` and `level_version`, the fixed
600-second window begins at that generation's immutable `INITIAL_LIQ` source
time. A retouch at or before 600 seconds appends to that Case and never moves
the clock. A touch after 600 seconds creates a new generation, immutable
baseline, and baseline job in the same transaction; the old still-open Case is
linked by an append-only supersession ledger and records `SUPERSEDED` history.
It remains available for Jones to close, but is ineligible for future E1
projection. A Jones-closed prior Case starts a later generation without a
supersession link. A distinct level/version may be concurrent.

## Baseline, lifetime, and concurrency

The initial LIQ facts and first current Renko snapshot are immutable Case
baseline facts. Later observations are append-only deltas. A baseline must never
invent historical Renko state.

There is no Case or Story TTL. A Story remains live until Jones records
`ENTERED` or `SKIPPED`; that decision closes both the Story and its mapped Case
append-only. Capture, model, or technical outcomes may be recorded as context,
but never impersonate a Jones close decision.

No global latest active Story owns Renko. A validated Renko observation is
persisted once where practical and independently projected to every eligible
`XAUUSD`/`ICMARKETS` Case; superseded Cases are excluded while their existing
projections remain immutable. LIQ side is never inferred as trade direction.

## Renko transport gate

Without an earlier active LIQ Case, Renko is persisted in reorder quarantine:
it creates no Case and no provider request. A qualifying LIQ received within
10 seconds projects the immutable observation to every eligible Case; restart
recovery uses the same ledger. An observation with no qualifying LIQ after that
grace is durably `ORPHAN_NO_PRIOR_LIQ`.

Only a distinct `RENKO_E1` increments that Case's `e1_count` and queues one
bounded incremental review. `E2`/`MAIN`/`FIRE`/`RESET` are durable context-only
projections: no Case creation, no E1 count, no review, and no close. Retry of
the same canonical observation is idempotent; a distinct E1 with identical
evidence is still a new event and increments the chain.

Every Renko record retains source time, receipt time, canonical payload hash,
validation disposition, and Case projection version before/after. Runtime never
fabricates historical Renko state to repair ordering.

## Lifecycle and evidence roles

Required states are `BASELINE_PENDING`, `ACTIVE`, internal
`CONTINUE_WATCHING`/`NO_CHANGE`, `THESIS_READY`, `REJECTED`, `EXPIRED`,
`INVALIDATED`, `TECHNICAL_FAILURE`, `WAITING_JONES`, `ENTERED`, `SKIPPED`, and
`CLOSED`, plus the effective lifecycle display state `SUPERSEDED`.
`SUPERSEDED` is not terminal and never impersonates a Jones decision.
Technical/capture/provider/schema failures are never trading
`REJECTED`. `THESIS_READY → WAITING_JONES → ENTERED|SKIPPED → CLOSED` requires
Jones. Only `ENTERED` and `SKIPPED` close a Story/Case; every transition is
append-only and auditable.

E1 bounded delta evidence contains price relative to the immutable LIQ level,
Renko state, 5-second price action, and confirmed closed-bar MACD 5m. It carries
the complete compact Case analysis chain (explicit 128-analysis safety bound; no
arbitrary last-six truncation). EXP, MACD, DXY, HTF, and structure remain
read-only evidence. `LIQ_TOUCH` remains the sole alert, wake, and Case trigger.

Confirmed closed-bar **MACD 1m** and **EXP 1m** remain optional future E1
evidence. The approved production `xau_intraday` layout keeps the 1m pane as
`volume_candles` (visual-context-only), and the read-only capture architecture
never derives numeric authority from a volume pane. Their absence is explicit
optional evidence debt, not a mandatory Case or decision gate.
