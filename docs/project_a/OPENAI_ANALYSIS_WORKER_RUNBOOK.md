# Project A Analysis Worker (provider-disabled)

> **CURRENT AUTHORITY: provider remains disabled.** The legacy port-8000
> webhook command and every provider activation command below are retained only
> as historical procedures; they are not active Project A startup paths. Do not
> start port 8000, enable a provider, or send any external output under this
> remediation. See [CURRENT_AUTHORITY](CURRENT_AUTHORITY.md).
>
> **Phase 1A database boundary:** all worker/CLI examples use the future
> dedicated `storage/project_a_case.db`. They are plan-only until separate
> runtime approval; `storage/project_a.db` is historical pre-Case evidence and
> is rejected by current Case entry points.

This slice is XAUUSD-only, `SHADOW`, `MT5_DEMO`, notify/write-disabled,
broker-disabled, and order-disabled. The future worker consumes the dedicated
Case V1 SQLite database, never the legacy alert database. It never automates
ChatGPT or a Codex browser task.

## Future runtime flow

No active Case ingress exists. If separately approved in the future, a Case-only
ingress may commit the canonical event, story/job identity, immutable audit
record, and `PENDING_CAPTURE` status in one transaction. The worker invokes one
configured loopback MCP tool; it does not poll a prebuilt evidence inbox. Set:

```powershell
$env:PROJECT_A_MCP_SERVER_URL='http://127.0.0.1:8765/mcp'
$env:PROJECT_A_MCP_CAPTURE_TOOL='project_a_capture_snapshot'
$env:PROJECT_A_CAPTURE_TOKEN='<set-locally-without-echoing>'
$env:PROJECT_A_CAPTURE_SERVER_PID='<verified-8765-listener-pid>'
```

The MCP result must bind the exact job, source event, stage, capture scope,
XAUUSD symbol, fresh structured-read completion, screenshot completion, capture
time, and image evidence IDs. The worker persists every returned image and
verifies its SHA-256. Missing, partial, stale, unbound, oversized, or
hash-mismatched evidence cannot reach the provider. `LIQ_BASELINE` requests use
the full baseline; `E1_DELTA` requests
use the latest materialised Story State, at most six immutable prior Grade
summaries, the current E1, and the new evidence delta. Old screenshot bytes are
not resent.

## Commands (PowerShell)

Set the common database path without printing secrets:

```powershell
$runtime='C:\Users\jones.w\TradingSys\trading-auto'
Set-Location $runtime
$env:PROJECT_A_DB='C:\Users\jones.w\TradingSys\trading-auto\storage\project_a_case.db'
```

The port-8000 webhook is quarantined M0 and must **not** be started for Project
A:

```powershell
# prohibited for active Project A: python -m ingest.webhook_server
```

Start the persistent worker in the safe provider-disabled mode:

```powershell
uv run --python 3.11 --with-requirements requirements.txt python -m project_a_analysis.worker --db $env:PROJECT_A_DB
```

Configure only the model identity (no default or fallback model is used):

```powershell
$env:PROJECT_A_OPENAI_MODEL='<Jones-approved-model-id>'
```

Verify worker heartbeat and inspect jobs/story:

```powershell
uv run --python 3.11 --with-requirements requirements.txt python -m project_a_analysis.cli --db $env:PROJECT_A_DB health
uv run --python 3.11 --with-requirements requirements.txt python -m project_a_analysis.cli --db $env:PROJECT_A_DB jobs --status PENDING_CAPTURE
uv run --python 3.11 --with-requirements requirements.txt python -m project_a_analysis.cli --db $env:PROJECT_A_DB jobs --status TECHNICAL_FAILURE
uv run --python 3.11 --with-requirements requirements.txt python -m project_a_analysis.cli --db $env:PROJECT_A_DB jobs --status COMPLETED
uv run --python 3.11 --with-requirements requirements.txt python -m project_a_analysis.cli --db $env:PROJECT_A_DB active-story
uv run --python 3.11 --with-requirements requirements.txt python -m project_a_analysis.cli --db $env:PROJECT_A_DB audit --limit 50
```

Record Jones's only two story-closing decisions:

```powershell
uv run --python 3.11 --with-requirements requirements.txt python -m project_a_analysis.cli --db $env:PROJECT_A_DB decision --story-id <story_id> --value ENTERED
uv run --python 3.11 --with-requirements requirements.txt python -m project_a_analysis.cli --db $env:PROJECT_A_DB decision --story-id <story_id> --value SKIPPED
```

Stop safely with `Ctrl+C`. For a hidden Windows process, record the returned PID
and stop only that exact PID before starting the same command again:

```powershell
$process = Start-Process uv -WorkingDirectory $runtime -WindowStyle Hidden -PassThru -ArgumentList @('run','--python','3.11','--with-requirements','requirements.txt','python','-m','project_a_analysis.worker','--db',$env:PROJECT_A_DB)
$process.Id
Stop-Process -Id <recorded-worker-pid>
```

## One-request real-provider activation gate

Do not put a key in source, `.env` committed files, commands, logs, or chat.
Before one Jones-approved SHADOW request, set these in the process environment:

```powershell
$env:OPENAI_API_KEY='<set-locally-without-echoing>'
$env:PROJECT_A_OPENAI_MODEL='<Jones-approved-model-id>'
$env:PROJECT_A_OPENAI_BILLING_CONFIRMED='true'
```

Inspect the captured job and compute the exact model-bound request manifest:

```powershell
uv run --python 3.11 --with-requirements requirements.txt python -m project_a_analysis.cli --db $env:PROJECT_A_DB jobs --status CAPTURED
uv run --python 3.11 --with-requirements requirements.txt python -m project_a_analysis.cli --db $env:PROJECT_A_DB request-manifest --job-id <job_id>
```

Then—and only after Jones approves that exact job and request SHA—run exactly:

```powershell
uv run --python 3.11 --with-requirements requirements.txt python -m project_a_analysis.worker --db $env:PROJECT_A_DB --once --approve-one-shadow-request --approved-job-id <job_id> --approved-request-sha256 <lowercase-64-hex>
```

The approval flag is rejected without `--once` and both identities. The worker
claims only that job and fails closed if the captured request hash changed.

The request contains the fixed analyst instructions, story/analysis identities,
bounded Story Memory, canonical trigger, structured evidence, evidence manifest,
and only the screenshots named and hash-verified by the completed manifest.
Screenshots are sent as base64 data URLs with `detail=high`. The response is
constrained and revalidated against `PROJECT_A_GRADE_SCHEMA_V1`; prose, missing
fields, additional fields, bad ranges, and identity changes fail as
`TECHNICAL_FAILURE`. The provider receives no tools.

Estimate text tokens from the final canonical request before approval (rough
planning approximation: UTF-8 character count divided by four). Image tokens
depend on the selected model, dimensions, and detail mode; use the selected
model's current official pricing/token calculator. Recommended spend control:
fund a small hard project budget, retain the one-request CLI gate, inspect the
request manifest and screenshot count, and set a usage alert below that budget
before the first call.

## Operational hardening (Prompt 5)

- **Python runtime:** worker entry points fail closed on any interpreter outside
  `>=3.11,<3.12`. See [PYTHON_RUNTIME_POLICY](PYTHON_RUNTIME_POLICY.md).
- **Self-driving quarantine sweep:** every `worker.tick()` runs a bounded
  (`<= 64/tick`), oldest-first, transactional, restart-safe reorder sweep
  **before** claiming capture/provider work. An observation that gains an
  eligible prior LIQ within the 10-second grace projects normally; one past grace
  becomes `ORPHAN_NO_PRIOR_LIQ`. Concurrent workers cannot double-project or
  double-orphan (single-writer transaction re-checks disposition). A sweep failure
  is recorded durably (`project_a_quarantine_sweep_health`) and returned, never
  raised — later work continues. Counters: pending reorder, projected, orphaned,
  oldest pending age, last successful sweep, last sweep failure.
- **Degraded-evidence gate:** while MACD 1m / EXP 1m are
  `PENDING_DEDICATED_1M_NUMERIC_SOURCE`, the deterministic gate caps the
  *materialised* outcome (grade &le; B, recommendation `WAIT`, no GO) regardless of
  provider prose. The immutable result row keeps the raw provider grade; the
  materialised Story State carries the capped effective grade; the cap reason and
  missing capabilities are recorded in the audit. No fabrication, no volume-pane /
  port-4999 / other-layout fallback.
- **Scalable Story Memory:** no 128-analysis hard stop. Each provider request
  carries the immutable baseline, latest materialised state, current delta, a
  complete chain manifest (every E1 count + identity + grade/recommendation),
  reproducible per-Case segments with stable content hashes (every material /
  opposing / invalidation transition preserved), and recent detailed summaries.
  It fails closed only if the canonical compact form exceeds the hard byte limit,
  recording the reason in `project_a_story_memory_health` and preserving the Case
  (never REJECT). No image bytes are ever resent.
- **Read-only Case Console:** see [CASE_CONSOLE](CASE_CONSOLE.md).

## Known limits and rollback

- Not deployed, not Operating; provider, writers, broker, MT5, and orders remain
  disabled by default; no external outputs are active.
- MACD 1m and EXP 1m numeric evidence remain
  `PENDING_DEDICATED_1M_NUMERIC_SOURCE` (see
  [PENDING_1M_NUMERIC_SOURCE_V1](PENDING_1M_NUMERIC_SOURCE_V1.md)).
- The analysis schema adds tables additively; a database carrying an earlier
  unreleased checksum fails closed and must be recreated before activation (no
  deployed migration). Rollback is code/config rollback before activation.
