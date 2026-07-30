# Isolated Canary Runbook (CONTROLLED_CANARY)

Status: **read-only vertical-slice truth proof tooling**. Not production, not a
release acceptance sample, not natural market evidence.

The `project_a_canary` package proves — in a fully isolated sandbox — that the
current branch contains a real working deep pipeline. It is never imported by the
production webhook, capture service, or analysis worker, so its synthetic ingress
and deterministic reviewer are unreachable in ordinary runtime mode.

## Isolation invariants (enforced in `runner.py`)

- loopback `127.0.0.1` only; dynamically verified free high ports;
- refuses ports `8000, 8765, 4999, 9222, 9333, 4040` (live webhook / live capture /
  legacy CDP / production 9222 / production 9333 / ngrok inspector);
- refuses any path resolving to `storage/` (active `project_a_case.db`, historical `project_a.db`,
  `project_a_capture_service.db`, `trading.db`, `project_a_capture_evidence`);
- fresh canary DB, fresh capture-service DB, fresh artifact root, fresh MCP
  evidence root, all under `%TEMP%\project-a-canary\<run_id>\`;
- in-memory capture token, never logged or committed;
- reads production Chrome **9333 read-only** under the existing strict capture
  guards (no chart/layout/study/alert/navigation mutation);
- provider network disabled — a deterministic reviewer replaces OpenAI;
- tears down only its own exact child PIDs; live processes untouched.

## Run

```bash
uv run --python 3.11 --with-requirements requirements.txt python -m project_a_canary.run
```

Evidence (run manifest, fresh DBs, capture artifacts, MCP evidence, redacted
process log, evidence index, teardown receipt) is written under
`%TEMP%\project-a-canary\<run_id>\` and is **never committed**. Every document
carries the labels `CONTROLLED_CANARY / NOT_NATURAL_MARKET_EVIDENCE /
NOT_RELEASE_ACCEPTANCE / PROVIDER_NETWORK_DISABLED / OUTPUTS_DISABLED /
BROKER_DISABLED / ORDER_PLACEMENT_DISABLED`.

## What it proves

Ingress → canonical event → durable Case → LIQ_BASELINE job → real read-only MCP
capture → structured evidence + screenshots + immutable manifest → deterministic
review → materialised Story State with optional future 1m context explicitly absent
→ RENKO_E1
delta → replay idempotency → worker restart. Never a duplicate Case, provider
network call, external output, order, or live-DB write. The current canary also
queues the durable Baseline/E1 Telegram and Notion payloads without dispatch,
creates any eligible hypothetical 1R candidate, and polls one real authenticated
read-only 5s outcome snapshot before restart.

Never copy canary DB rows into a production/runtime database.

## Known blockers exposed by canary runs (not code defects)

- **5B (fixed in 5B-R1):** the raw producer adapter canonicalised LIQ `level_price`
  as a JSON number, which `CaptureToolRequest` (exact decimal string) rejected
  before any capture request. Fixed by a lossless decimal-string conversion at the
  capture-request boundary only (`store._capture_liquidity_facts`); the dedupe
  fingerprint and immutable baseline facts keep the canonical numeric form. The
  real capture request now reaches `begin_request` (canary `capture_requests>0`).
- **5B-R1 remaining live-layout blocker:** the LIQ_BASELINE capture then fails
  `STRUCTURED_READ_INCOMPLETE: 5m study /MACD|Convergence/ match count is 0`. A
  read-only study inventory of the live `cpPWuLlN` layout shows MACD ("Moving
  Average Convergence Divergence") and "Expansion Leg Signal V3" are on the **1m
  volume-candles pane**, while the **5m standard-candles pane** (the plan's numeric
  authority) has only Liquidity Levels V2 — **no MACD**. `read_9333_xau_macd_5m`
  therefore finds nothing. This is a live TradingView layout condition, not a code
  defect, and must be resolved by a human adding the MACD study to the 5m
  standard-candles pane (or reconciling the capture plan with the layout). Do not
  modify TradingView from tooling.
- **5B-R2 progression:** after a human added the standard MACD study to the 5m
  standard-candles pane, a read-only inventory confirmed layout `cpPWuLlN`, 5m =
  standard_candles with exactly one MACD study, 1m = volume_candles with its MACD +
  Expansion studies unchanged, no browser mutation. The real capture then advanced
  past MACD 5m and 15m/30m and the Renko 5s study (all present) to the next
  required study: `STRUCTURED_READ_INCOMPLETE: 5m study /SNR|HPA|support|resistance/
  match count is 0`. A full required-study inventory shows this SNR/HPA read on the
  5m pane is the **only** remaining missing study (the 5m "Liquidity Levels V2" study
  does not match the SNR/HPA contract). Next gate: a human adds a support/resistance
  (SNR/HPA) study whose description matches `SNR|HPA|support|resistance` to the 5m
  standard-candles pane; do not weaken the read or alter TradingView from tooling.
- **5B ontology reset (current authority — supersedes the SNR/HPA notes above,
  which are LEGACY / NON-AUTHORITATIVE progression history):** per Jones's product
  decision, **SNR = Liquidity Levels V2** — one concept, one evidence authority.
  The capture pipeline no longer has a separate SNR/HPA study, read, kind, or
  regex, and **HPA is removed** from the active Case/Renko runtime surface. The
  active LIQ_BASELINE plan now reads `read_9333_xau_liquidity_levels_v2`
  (`LIQUIDITY_LEVELS_V2`) matching the exact study identity "Liquidity Levels V2",
  under capture plan version `project_a.capture_plan/1.4` (new LIQ_BASELINE hash;
  E1_DELTA unchanged). `tests/test_project_a_ontology_liquidity_levels_v2.py`
  guards the active surface against reintroduction of HPA or an independent SNR
  model. The legacy Section-2 wire contracts and the M0 `/analyze` system retain
  their own historical SNR/HPA and are not part of the current Case/Renko runtime.
- **5B ontology-reset remaining blocker (capture read-shape, not ontology):** with
  the identity now correct, the capture finds the Liquidity Levels V2 study on the
  5m pane but the read fails `STRUCTURED_READ_INCOMPLETE: study values or plot
  metadata are missing`. A read-only inspection shows the live "Liquidity Levels V2
  – 5m Body – MTF Confluence" study exposes `closed=None`, `current=None`,
  `plots=[]` — it is a line/box drawing indicator with no `plot()` series, and the
  fixed SHA-attested read-state script `tradingview_read_state` v1.1 does not
  extract line/box drawings. The `_plot_values`-based read therefore has nothing to
  read. (The pre-migration SNR/HPA regex read would also have failed — it matched no
  live study.) Next gate (design + capture-script decision, not this task): either
  extend the attested read-state capture script to expose Liquidity Levels V2
  line/box level values, or redefine what the LIQUIDITY_LEVELS_V2 read extracts
  (e.g., level context from the immutable LIQ_V2 event rather than the drawing
  study). Do not weaken the read or alter TradingView to obtain green.
- **5B-R4 event-authority capture (current authority — supersedes the plot-value
  read):** the Liquidity Levels V2 study exposes no plot series, so the capture no
  longer extracts numeric plot values from it. Under capture plan version
  `project_a.capture_plan/1.6` the LIQUIDITY_LEVELS_V2 read produces one evidence
  object with two provenance components: **event_facts** (authoritative numeric
  touched-level facts — level_price/id/version/side/touch/producer/event_time —
  sourced from the immutable LIQ_V2 canonical event, provenance
  `IMMUTABLE_LIQ_V2_CANONICAL_EVENT`, marked TOUCHED_LEVEL_ONLY not a complete level
  map) and **chart_confirmation** (exact-identity study presence on the 5m
  standard pane + bound screenshot/view identity, `PRESENCE_AND_SCREENSHOT_ONLY`).
  These are two provenance components of one authority, never two votes. Empty
  plots / None closed no longer fail; missing/ambiguous/wrong study identity still
  fails closed. New LIQ_BASELINE hash `1c8d90fd…` (E1_DELTA unchanged). Guarded by
  `tests/test_project_a_liquidity_levels_v2_event_authority.py` (8) +
  `tests/test_project_a_ontology_liquidity_levels_v2.py`.
- **5B-R4 remaining live blocker (environment, not code/ontology):** the fresh
  canary now fails earlier at view validation — `SOURCE_STALE: cpPWuLlN/5m bar is
  stale`. A read-only bar-age check shows the live 9333 XAU intraday 5m and 1m
  current bars are ~24,800 s (~6.9 h) old — the intraday chart is frozen. The
  capture correctly fails closed on stale data. Next gate (human/environment, not
  tooling): refresh/repair the live 9333 intraday tab (or wait for the market
  session) so the 5m/1m bars are fresh, then re-run `python -m project_a_canary.run`.
  The event-authority design is verified against fresh-bar fixtures.
