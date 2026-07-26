# Baseline / E1 Product Analysis Contract

Status: **CURRENT PRODUCT AUTHORITY — Phase 2A**.

## Case and numeric authority

Only a confirmed `LIQ_V2` revision `9` `LIQ_TOUCH` creates a Case. Pre-LIQ
`RENKO_E1` creates neither a Case nor a Story. A Case binds immutable LIQ event
facts: level identity, version, side, exact touched price, touch count, and
touch time. `SNR` is only a business alias for Liquidity Levels V2; HPA,
parallel SNR models, and legacy M0 are not active authority.

LIQ event facts are the sole numeric Liquidity Level authority. The exact
TradingView `Liquidity Levels V2` study may attest study presence and provide
visual confirmation, but its plot values are never extracted or inferred. A
1-minute source, screenshot, MACD, DXY, Expansion, or legacy source cannot
replace the immutable LIQ touched-level number.

## Result contract

`grade` is the canonical **Opportunity Grade** (`A+`, `A`, `B+`, `B`, `C`, or
`UNGRADABLE`). It is independent of `entry_gate` and `entry_decision`.

| Stage | Entry Gate | Entry Decision | Required result |
|---|---|---|---|
| `LIQ_BASELINE` | `E1_REQUIRED` | `WAIT` | Complete Baseline where Evidence permits; no entry even for an A/A+ Grade. |
| post-LIQ `E1_DELTA` | `E1_REVIEWED` | `IN`, `WAIT`, or `OUT` | Incremental result referencing immutable Baseline and previous Story state. |

Baseline covers LIQ facts, Expansion/touch reaction, higher-timeframe and
multi-timeframe context, MACD, DXY, supporting and counter-Evidence,
invalidation, and Opportunity Grade where Evidence is available. It is not a
Grade-B preview. Missing, stale, ambiguous, or delayed Evidence fails closed to
`WAIT`.

Every distinct valid post-LIQ E1 increments the Case count exactly once and
persists an auditable incremental result. `what_changed` is mandatory for E1;
unchanged Evidence uses `NO_MATERIAL_CHANGE`. Ordinary E1 reuses immutable
Baseline facts and bounded Story Memory; it does not redo Baseline analysis.

## Minimum hybrid Evidence Contract

| Classification | Minimum fields / purpose |
|---|---|
| Immutable Case facts | LIQ identity, side, touched price/time, level version, touch count |
| Numeric market context | current and closed-bar price, Expansion, MACD, DXY, freshness |
| Visual context | approved screenshots, structure/reaction shape, exact-study presence |
| Analysis result | Opportunity Grade, Entry Gate, Entry Decision, evidence, counter-evidence, invalidation |
| Incremental delta | E1 facts, previous Story state, E1 count, `what_changed` |
| Provenance/latency | trusted receipt, source/capture provenance, eight trajectory timestamps |
| Optional/future | bounded 1m MACD and Expansion numeric context only |

The 1m capability is bounded market context only. It is not a level authority,
SNR/HPA substitute, Case creator, or directional vote.

## Latency contract (instrumentation only)

Baseline target/P95/hard timeout: 30s / 45s / 60s. E1 target/P95/hard timeout:
8s / 15s / 20s. The required trajectory fields are:

`event_received_at`, `case_loaded_or_created_at`, `evidence_started_at`,
`evidence_ready_at`, `analysis_started_at`, `analysis_completed_at`,
`result_persisted_at`, and `notification_ready_at`.

Fields are nullable until actually observed and must be monotonic where present.
Hard timeout states are `ANALYSIS_DELAYED` (or `INCOMPLETE_EVIDENCE` for an
incomplete Baseline) with Entry Decision `WAIT`. This contract defines future
measurement; it makes no SLA-achievement claim.
