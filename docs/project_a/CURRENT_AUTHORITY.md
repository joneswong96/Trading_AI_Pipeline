# Current Project A authority and topology

Status: **CURRENT AUTHORITY / PARTIALLY IMPLEMENTED / NOT OPERATING**.
This document supersedes every unlabelled legacy M0 and Session 0–5 planning
statement for active Project A.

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

The LIQ canonical event and immutable Case facts are the only numeric level
authority. The TradingView `Liquidity Levels V2` study is required only for
exact-study presence and bound screenshot/view confirmation. It supplies no
numeric plot authority. HPA, `SNR_HPA`, and independent SNR level reads are
forbidden; the active capture-plan guard fails closed if they return.

## Current source and runtime topology

| Component | Current authority |
|---|---|
| Case path | `project_a/case_contract.py`, `project_a_analysis/store.py`, `project_a_analysis/case_schema.py`, `ingest/project_a/raw_producer_adapter.py`; `project_a_ingress` is an explicit authenticated live composition root, started only by separate Owner authorization |
| Capture | `project_a_capture_service`, loopback `127.0.0.1:8765`, fixed plan `project_a.capture_plan/1.5` |
| Browser evidence | Chrome CDP `9333`; `9222` may be supplemental only when an approved plan selects it; `4999` is test/acceptance only |
| Worker | `python -m project_a_analysis.worker --db <Project A DB>` |
| Case V1 database | `storage/project_a_case.db` only; opening the approved dedicated Case DB through current `AnalysisStore` creates managed `project_a_case_*` schema |
| Historical database | `storage/project_a.db` is **HISTORICAL / PRE-CASE / READ-ONLY EVIDENCE**. It is not Case V1 authority and must never receive Case schema or Case writes. |
| Console | `python -m project_a_analysis.console --db <Project A Case DB> <command>`; local read-only operator view |
| Outputs | Provider, Telegram, Notion runtime output, writers, MT5, broker, and orders are disabled |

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
The next evidence gate is a fresh, read-only plan-1.5 capture with a fresh live
source, followed by durable Case/Console evidence. It is not authorised by this
document.

The future dedicated-DB initialization procedure is plan-only in
[`CASE_V1_DATABASE_INITIALIZATION_PLAN.md`](CASE_V1_DATABASE_INITIALIZATION_PLAN.md).
