# Project A Case Contract V1

**Status:** `APPROVED_AUTHORITY_PARTIALLY_IMPLEMENTED`
**Contract:** `project_a.case_contract/1.0`
**Scope:** vocabulary, admission constraints, and required future runtime behavior.

This is the canonical authority for a Project A Case. It does not authorize a
runtime migration, provider request, writer, broker, order, TradingView change,
or production evidence generation.

## Implementation status

Case persistence, deterministic LIQ identity/generation, retouch history,
immutable LIQ baseline bindings, concurrent Case queries, and the 60-minute
eligibility boundary are implemented. Renko projection, lifecycle sweeping,
provider/output/broker activation, and deployment are not implemented. This
branch is **not deployable**.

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
genuine retouch advances both `touch_count` and source time. It appends to the
active Case with the same `level_id` and `level_version`, never rewrites that
Case's first baseline, and may create a new generation only after the prior Case
is terminal. A distinct level/version may be concurrent.

## Baseline, TTL, and concurrency

The initial LIQ facts and first current Renko snapshot are immutable Case
baseline facts. Later observations are append-only deltas. A baseline must never
invent historical Renko state.

The SHADOW V1 hard TTL is **3,600 seconds (60 minutes)** from initial valid LIQ
Case creation. Retouches never extend it. Expiry transitions `EXPIRED` then
`CLOSED` and must preserve audit history.

No global latest active Story owns Renko. A validated Renko observation is
persisted once where practical and independently projected to every eligible
active `XAUUSD`/`ICMARKETS` Case; LIQ side is never inferred as trade direction.

## Renko transport gate

Without an active LIQ Case, Renko is telemetry/quarantine only: it creates no
Case and no provider request. With eligible Cases, a fresh distinct
`E1`/`E2`/`MAIN`/`FIRE`/`RESET` observation is a material incremental update and
queues one bounded review per Case. A repeated fingerprint is `NO_CHANGE`; a
poll with no material change is `CONTINUE_WATCHING`. `RESET` is material, not an
automatic invalidation.

Future runtime must retain a bounded, durable reorder window. Events arriving
outside it remain quarantined with their receipt/source timestamps; runtime must
not fabricate past Renko state to repair ordering.

## Lifecycle and evidence roles

Required states are `BASELINE_PENDING`, `ACTIVE`, internal
`CONTINUE_WATCHING`/`NO_CHANGE`, `THESIS_READY`, `REJECTED`, `EXPIRED`,
`INVALIDATED`, `TECHNICAL_FAILURE`, `WAITING_JONES`, `ENTERED`, `SKIPPED`, and
`CLOSED`. Technical/capture/provider/schema failures are never trading
`REJECTED`. `THESIS_READY → WAITING_JONES → ENTERED|SKIPPED → CLOSED` requires
Jones. `REJECTED`, `EXPIRED`, and `INVALIDATED` can close deterministically,
with every transition append-only and auditable.

EXP 1m, confirmed closed-bar MACD 1m/5m/15m/30m, DXY, HTF, and structure are
read-only evidence. Renko is Case-gated incremental evidence. `LIQ_TOUCH`
remains the sole alert, wake, and Case trigger.
