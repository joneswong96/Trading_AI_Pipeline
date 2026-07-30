# Current Project A authority and topology

Status: **CURRENT AUTHORITY / PARTIALLY IMPLEMENTED / NOT OPERATING**.
This document supersedes every unlabelled legacy M0 and Session 0–5 planning
statement for active Project A.

Owner decisions made on 2026-07-30 supersede conflicting product semantics in
older Case documents. Their exact record is
[`OWNER_DECISIONS_2026_07_30.md`](OWNER_DECISIONS_2026_07_30.md), and the
controlled delivery sequence is
[`IMPLEMENTATION_PLAN_V1_1.md`](IMPLEMENTATION_PLAN_V1_1.md). Current runtime
status remains unchanged until each step is integrated and proven.

## Product and authority

Project A is a read-only durable XAUUSD Case flow with a local read-only Case
Console. A valid confirmed `LIQ_V2` revision `9` `LIQ_TOUCH` for
`ICMARKETS:XAUUSD` 5m is the sole Case creator. Only a distinct post-LIQ
`RENKO_E1` queues bounded incremental review; E2/Main/Fire/Reset are durable
context only.

Baseline Opportunity Grade is independent of entry readiness: a Baseline may
retain any canonical Grade but always records `E1_REQUIRED` / `WAIT`. A valid
post-LIQ E1 is incremental, records `what_changed` (including
`NO_MATERIAL_CHANGE`), and may make an `IN`, `WAIT`, or `OUT` Entry Decision.
The current product contract and latency instrumentation fields are defined in
[`BASELINE_E1_PRODUCT_CONTRACT.md`](BASELINE_E1_PRODUCT_CONTRACT.md).

Every valid LIQ Case receives analysis; `IGNORE` is no longer a normal product
recommendation. A fixed 600-second grouping window starts at the first 1m LIQ
touch and retouches do not reset it. A later same-level touch starts a new
generation and makes the earlier Case `SUPERSEDED` for future E1 projection
without impersonating a Jones close decision. These rules now exist in the
pure policy layer and the tested Case V2 database/store implementation.
Case V2 uses an additive, append-only supersession ledger and fail-closed
managed V1-to-V2 migration. This is source and isolated-test evidence only:
the production Case database has not been migrated or started.

The approved future analysis routing is Sol for full Baseline, Terra for normal
incremental E1 analysis, and one bounded Sol re-review for direction reversal,
source conflict, or invalid evidence. Each material executable E1 may create an
independent structure-stop, 1R, 24-hour hypothetical outcome. Confidence must
be labelled as an uncalibrated AI estimate.

The deterministic Baseline/E1 routing gate and Grade V2 output contract are
implemented and regression-tested against isolated databases (`915 passed,
1 skipped`): Baselines select
`gpt-5.6-sol`, normal E1s select `gpt-5.6-terra`, and only one Sol review may
follow a direction reversal or conflicting/invalid evidence. The append-only
routing ledger records route, model, medium reasoning effort, request SHA, and
each returned candidate. Returned candidates survive process loss so a restart
does not repeat a paid provider call. This is not deployed or Operating; no
live provider request was made by this implementation.

The LIQ canonical event and immutable Case facts are the only numeric level
authority. The TradingView `Liquidity Levels V2` study is required only for
exact-study presence and bound screenshot/view confirmation. It supplies no
numeric plot authority. HPA, `SNR_HPA`, and independent SNR level reads are
forbidden; the active capture-plan guard fails closed if they return.

## Current source and runtime topology

| Component | Current authority |
|---|---|
| Case path | `project_a/case_contract.py`, `project_a_analysis/store.py`, `project_a_analysis/case_schema.py`, `ingest/project_a/raw_producer_adapter.py`; `project_a_ingress` is an explicit authenticated live composition root, started only by separate Owner authorization |
| Capture | `project_a_capture_service`, loopback `127.0.0.1:8765`, fixed plan `project_a.capture_plan/1.7` |
| Browser evidence | Chrome CDP `9333` remains read-only evidence; implemented/tested (not deployed) 9222 is exact-target supplemental structured evidence; `4999` is test/acceptance only |
| Worker | `python -m project_a_analysis.worker --db <Project A DB>` |
| Case database | `storage/project_a_case.db` only; current source defines managed Case schema V2 with an additive V1-to-V2 migration, but the production file has not been opened or migrated by this build |
| Historical database | `storage/project_a.db` is **HISTORICAL / PRE-CASE / READ-ONLY EVIDENCE**. It is not Case V1 authority and must never receive Case schema or Case writes. |
| Console | `python -m project_a_analysis.console --db <Project A Case DB> <command>`; local read-only operator view |
| Outputs | A SQLite durable-output gate is implemented and regression-tested on isolated databases (`927 passed, 1 skipped`): validated Baselines and material E1s atomically enqueue independently for Telegram and Notion Call Log V1, with per-destination retry/dead-letter, audited restart recovery, integrity checks, and Jones decision output. Telegram cards say WATCH/material E1, direction-specific uncalibrated AI WIN%, SHADOW, notify-only, and no order. Remote delivery is honestly at-least-once. The explicit long-running dispatcher remains disabled by default and has not been deployed or used with live credentials; MT5, broker, and orders remain out of scope. |

Port 8000 (`python -m ingest.webhook_server`) is **quarantined legacy M0**, not
an active Project A component. It must not be started or used by Project A.
The replacement Case-only ingress is `python -m project_a_ingress`. Its live
entrypoint reads the current-user `ProjectA/IngressToken` only into the
in-process application closure and binds only `127.0.0.1:8000`; it is stopped
unless separately Owner-authorized. Importing `project_a_ingress.app` remains
inactive-by-default for isolated tests and opens no listener.

Case worker, Console, CLI, and current raw-ingest configuration fail closed if
pointed at the historical DB. They accept only the exact dedicated production
path or an explicitly supplied OS-temporary path for isolated tests.

## M0 boundary

M0 source remains preserved for historical inspection and possible future
reconsideration. `analyze/`, `scheduler/`, legacy parser/trigger, M0 capture,
assets configuration, M0 prompts, and Session 2–5/output/reviewer artifacts
are **QUARANTINED / PARKED / NON-AUTHORITATIVE / NOT PART OF ACTIVE PROJECT A**.
They cannot define Project A startup, databases, analysis, notifications, or
outputs.

## Maturity and next gate

No Integrated, Validated, Operating, or `VERTICAL_SLICE_PROVEN` claim is valid.
Case V2 persistence is implemented and regression-tested against isolated
temporary databases, including the exact 600-second boundary, non-resetting
retouches, supersession, E1 exclusion, restart/idempotence, migration rollback,
and partial-schema rejection. Gate 3 controlled 9222 structured evidence is
implemented and focused-tested, not deployed or Operating. It uses a versioned
exact registry and only `Runtime.evaluate` on a single exact
`/devtools/page/<target_id>` socket per saved layout. Vendor provenance is
`tradingview-mcp@1.0.0`, commit `4795784a19dd64ff4e2649d2499a536b01bd2d68`;
Project A hardens that vendored bridge by forbidding first-fuzzy-target behavior.
Deployment preflight requires XAU layouts `cpPWuLlN` (5m/1m type 19),
`avpCVaw2` (30m/15m type 19), and `X8AjBAIW` (4H/1H type 1), each with exact
MACD identity. Runtime capture treats every 9222 read as supplemental so a
later tab outage becomes explicit `UNAVAILABLE` and cannot deadlock the
authoritative 9333 path. `ocVwlz2C` DXY 1m and XAU 15s type-19 reads are
optional. `paH6jur7`/Renko V2 is not authoritative; post-LIQ `RENKO_E1`
remains E1 producer authority. Conflicting overlapping fields remain
`CONFLICT`; neither source replaces the other. Bid/ask/spread are UNAVAILABLE
unless directly exposed.

The fresh combined preflight completed at `2026-07-30T07:30:06.250Z` with all
five 9333 views and all eight 9222 structured reads complete, no browser
mutation, capture plan `project_a.capture_plan/1.7`, registry
`project_a.9222_registry/1.1`, and immutable manifest SHA-256
`5a6ce527293aed4e8a7f258df97260c2ce059d46feabc5c570e327f63467e87d`.
The manifest is stored under
`storage/project_a_mcp_evidence/preflight/preflight_5a6ce527293aed4e8a7f258df97260c2ce059d46feabc5c570e327f63467e87d.json`.
Live provider, Telegram, and Notion runtime activation remain later shadow
gates and require fresh end-to-end evidence.

The future dedicated-DB initialization procedure is plan-only in
[`CASE_V1_DATABASE_INITIALIZATION_PLAN.md`](CASE_V1_DATABASE_INITIALIZATION_PLAN.md).

## Hypothetical 1R outcome service

The durable 1R core and its read-only collector are implemented and focused
tested on isolated databases (`160 passed` across outcome, capture, credential,
and analysis-worker suites), but are not yet deployed or Operating.

Each material executable E1 independently locks the confirmed Renko E1 5s
close. A LONG uses the latest confirmed swing low below entry and a SHORT uses
the latest confirmed swing high above entry, with three confirmed bars on each
side. No legal structure produces `WAIT_STRUCTURE`; otherwise the target is
exactly 1R and expiry is entry plus 24 hours. Confirmed 5s bars resolve first TP
as `WIN`, first SL as `LOSE`, and a same-smallest-bar double touch as
`AMBIGUOUS`. Bars after expiry cannot backfill an outcome.

Capture plan `project_a.capture_plan/1.7` adds 25 bounded chronological
confirmed 5s OHLC bars to E1 evidence. The authenticated loopback capture
service exposes a second exact read-only tool, `project_a_outcome_snapshot`, for
the approved 9333 `YclFo8Ax` Renko view. It performs only the repository-pinned
`Runtime.evaluate`; it has no screenshot or browser-mutation method. One
snapshot is SHA-verified and reused across all open candidates. Window overlap,
snapshot identity, bar identity, coverage, state history, and poll attempts are
durable; missing overlap records `GAP` and blocks unsupported
WIN/LOSE/EXPIRED conclusions.

The poller is disabled unless
`PROJECT_A_OUTCOME_TRACKING_ENABLED=1`, pins the exact 8765 listener PID, and
receives its token only through the Windows Credential Manager launcher.
Candidate failures are isolated. It cannot call the model, Telegram, Notion,
MT5, a broker, or any order path.
