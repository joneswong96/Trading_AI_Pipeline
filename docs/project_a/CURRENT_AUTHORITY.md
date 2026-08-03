# Current Project A authority and topology

Status: **CURRENT AUTHORITY / V1 SOURCE COMPLETE / CONTROLLED-SHADOW VALIDATED / NATURAL LIQ INTAKE＋CAPTURE PROVEN / LIVE AI ACTIVATION PENDING / PROFILE＋POSITION V2 SOURCE VALIDATED**.
This document supersedes every unlabelled legacy M0 and Session 0–5 planning
statement for active Project A.

Owner decisions made on 2026-07-30 supersede conflicting product semantics in
older Case documents. Their exact record is
[`OWNER_DECISIONS_2026_07_30.md`](OWNER_DECISIONS_2026_07_30.md), and the
controlled delivery sequence is
[`IMPLEMENTATION_PLAN_V1_1.md`](IMPLEMENTATION_PLAN_V1_1.md). The final
implementation and deployment evidence is recorded in
[`RELEASE_EVIDENCE_2026_07_30.md`](RELEASE_EVIDENCE_2026_07_30.md).
The additive Swing/multi-profile decisions approved on 2026-08-03 are recorded
in [`OWNER_DECISIONS_2026_08_03.md`](OWNER_DECISIONS_2026_08_03.md). They do not
reinterpret or activate historical XAU evidence.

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
the production Case database is migrated, backed up, and in use by the
loopback-only Shadow runtime.

The approved future analysis routing is Sol for full Baseline, Terra for normal
incremental E1 analysis, and one bounded Sol re-review for direction reversal,
source conflict, or invalid evidence. Each material executable E1 may create an
independent structure-stop, 1R, 24-hour hypothetical outcome. Confidence must
be labelled as an uncalibrated AI estimate.

The deterministic Baseline/E1 routing gate and Grade V2 output contract are
implemented and regression-tested (`949 passed, 1 skipped`): Baselines select
`gpt-5.6-sol`, normal E1s select `gpt-5.6-terra`, and only one Sol review may
follow a direction reversal or conflicting/invalid evidence. The append-only
routing ledger records route, model, medium reasoning effort, request SHA, and
each returned candidate. Returned candidates survive process loss so a restart
does not repeat a paid provider call. The worker is deployed with provider
calls fail-closed because neither `OPENAI_API_KEY` nor
`PROJECT_A_OPENAI_BILLING_CONFIRMED=1` is configured. No live provider request
has therefore been made.

The LIQ canonical event and immutable Case facts are the only numeric level
authority. The TradingView `Liquidity Levels V2` study is required only for
exact-study presence and bound screenshot/view confirmation. It supplies no
numeric plot authority. HPA, `SNR_HPA`, and independent SNR level reads are
forbidden; the active capture-plan guard fails closed if they return.

## Current source and runtime topology

| Component | Current authority |
|---|---|
| Case path | `project_a/case_contract.py`, `project_a_analysis/store.py`, `project_a_analysis/case_schema.py`, `ingest/project_a/raw_producer_adapter.py`; `project_a_ingress` is the authenticated continuous live composition root |
| Capture | `project_a_capture_service`, loopback `127.0.0.1:8765`, fixed plan `project_a.capture_plan/1.7` |
| Browser evidence | Chrome CDP `9333` is the authoritative read-only evidence surface; `9222` is deployed as exact-target supplemental structured evidence; `4999` is test/acceptance only |
| Worker | `python -m project_a_analysis.worker --db <Project A DB>` |
| Case database | `storage/project_a_case.db` only; managed Case schema V2 is deployed with additive migrations and passed live `quick_check` |
| Historical database | `storage/project_a.db` is **HISTORICAL / PRE-CASE / READ-ONLY EVIDENCE**. It is not Case V1 authority and must never receive Case schema or Case writes. |
| Console | `python -m project_a_analysis.console --db <Project A Case DB> <command>`; local read-only operator view |
| Outputs | SQLite durable outputs atomically enqueue independently for Telegram and Notion Call Log V1, with per-destination retry/dead-letter, restart recovery, integrity checks, and Jones decision output. The dispatcher is deployed and enabled; there were no pending live outputs at deployment because the AI provider is not activated. Remote delivery is honestly at-least-once. MT5, broker, and orders remain out of scope. |

The legacy `python -m ingest.webhook_server` composition is **quarantined
legacy M0** and must not be used by Project A. Port 8000 now runs only the
replacement Case-only ingress, `python -m project_a_ingress`. Its live
entrypoint reads the current-user `ProjectA/IngressToken` only into the
in-process application closure and binds only `127.0.0.1:8000`. Unauthenticated
alert submission returns `401`, and `/docs` is not exposed. Importing
`project_a_ingress.app` remains inactive-by-default for isolated tests and
opens no listener. Production continuously projects every valid fresh LIQ
event; the one-shot `A-NATURAL` gates remain acceptance-test controls only and
are not part of the production runtime.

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

## Maturity and remaining activation gate

`VERTICAL_SLICE_PROVEN` is valid only for the controlled, provider-network-
disabled canary described in the release evidence. It is explicitly not
natural-market AI/output acceptance and not evidence of a live Sol/Terra API
call or external Telegram/Notion delivery. Natural LIQ intake, Case creation,
and full Baseline capture are separately proven by the 2026-07-31 incident
record in the release evidence. Case V2 persistence is implemented,
deployed, and regression-tested, including the exact 600-second boundary,
non-resetting retouches, supersession, E1 exclusion, restart/idempotence,
migration rollback, and partial-schema rejection. Gate 3 exact 9222 structured
evidence is deployed. It uses a versioned exact registry and only
`Runtime.evaluate` on a single exact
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
For the automated provider path, the remaining activation gate is an
owner-supplied provider credential and explicit billing confirmation. It is not
a blocker for the isolated `MANUAL_CODEX_SIMULATION` acceptance paths. Once an
automated provider is separately enabled, the already captured natural Case can
receive its Sol Baseline; a later material E1, external Telegram/Notion
delivery, and the applicable profile outcome lifecycle must be observed and
appended as operating evidence. This is an activation check, not permission to
reinterpret a simulation as provider or natural-market evidence.

## Additive profile and Position V2 boundary

`project_a.market_profile/1` defines the only supported timeframe vocabulary:
`W,D,4H,1H,15m,5m,1m,5s`. Each profile declares its required, optional,
context, and entry timeframes; no Case silently requires all eight. The
existing enabled XAU profile remains `INTRADAY_COMPAT_V1` and retains its
historical 1R/24h behavior. Swing/Position profiles use the additive
`project_a_position_v2_*` ledger and require null target/expiry. They may close
only on recorded STOP, Jones, labelled Codex simulation, or ratified
invalidation evidence.

The initial `spy_amex_shadow_swing_v1` profile is disabled. Its 1H LIQ alert can
be accepted only by the OS-temporary, profile-ID/SHA-pinned shadow ledger; it
has hard-coded zero Case, research, capture, provider, writer, and order
eligibility. A disabled Position profile can create a candidate only in an OS
temporary database with `CODEX_SIMULATION` origin. This proves contract
isolation, not live multi-symbol or Swing readiness.

The provider-free Renko acceptance and disabled SPY Swing acceptance both use
OS-temporary databases, produce no external output, and retain the explicit
`MANUAL_CODEX_SIMULATION` label. A natural post-LIQ Renko V3 E1 remains required
for natural-market acceptance.

## Screenshot visual freshness boundary

Capture source now records numeric and visual freshness separately. Structured
numeric reads remain `FRESH` only under their existing confirmed-bar checks.
Screenshot capture records pre/post read-only runtime target-state observations,
but absent a browser-provided render token its pixels are `UNVERIFIED`, not `FRESH`; the
overall evidence state is consequently `MIXED`. A stale post-render state fails
closed. Historical captures without the additive attestation fields remain
readable but are displayed as visual `UNVERIFIED`; no historical record is
rewritten. This is a source/tested contract change, not evidence that a live
runtime has been restarted or redeployed.

The 2026-08-03 complete regression is `962 passed, 1 skipped`. Focused
cross-module acceptance is `190 passed`. Both Project A simulation CLIs were
also executed directly and returned their labelled, zero-external-side-effect
invariants. See [`RELEASE_EVIDENCE_2026_08_03.md`](RELEASE_EVIDENCE_2026_08_03.md).

## Hypothetical 1R outcome service

The durable 1R core and its read-only collector are implemented, deployed, and
focused-tested (`160 passed` across outcome, capture, credential, and
analysis-worker suites). The worker is enabled and idle until a material
executable E1 creates an open candidate.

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
