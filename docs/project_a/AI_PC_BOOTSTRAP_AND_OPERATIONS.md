# Project A AI PC bootstrap and controlled operations

Status: **operator runbook; no command below authorises trading, provider use, or
external output.** Read `CURRENT_AUTHORITY.md` first. Use a separate Windows
user/PC for this runtime; do not copy a production database, browser profile,
credential, `.env`, or token into a repository clone.

## 1. Clean machine bootstrap

```powershell
git clone https://github.com/joneswong96/Trading_AI_Pipeline.git C:\TradingSys\trading-auto
Set-Location C:\TradingSys\trading-auto
git rev-parse HEAD
py -3.11 --version                 # Python 3.11 only
node --version                      # Node 18 or newer
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest tests\test_project_a_capture_service.py tests\test_project_a_analysis_worker.py -q
```

Keep `storage/project_a.db` historical and read-only. The active Case DB path is
`storage/project_a_case.db`; a fresh PC must use a newly authorised dedicated
Case DB, never a copied live DB. Do not use `git reset`, unpinned `pip install`,
or a global package upgrade as recovery.

### Pinned TradingView MCP on 9222

Project A has two distinct MCP surfaces. The Python server on 8765 is the
production-compatible fixed-plan evidence service. The Node server on 9222 is
the separately controlled TradingView Desktop bridge used by Codex for
profile-pinned inspection and future multi-symbol shadow work. Never treat a
successful 9222 read as permission to replace the 8765/canonical XAU path.

Install the exact reviewed upstream revision beside the repository:

```powershell
New-Item -ItemType Directory -Force C:\TradingSys\vendor | Out-Null
git clone https://github.com/tradesdontlie/tradingview-mcp.git C:\TradingSys\vendor\tradingview-mcp
git -C C:\TradingSys\vendor\tradingview-mcp checkout --detach 4795784a19dd64ff4e2649d2499a536b01bd2d68
git -C C:\TradingSys\vendor\tradingview-mcp rev-parse HEAD
Set-Location C:\TradingSys\vendor\tradingview-mcp
npm ci
node .\src\cli\index.js status
```

The printed revision must be exactly
`4795784a19dd64ff4e2649d2499a536b01bd2d68`. Do not run `npm audit fix`, update
the lock file, import the upstream agent instructions, or expose 9222 beyond
loopback.

## 2. Browser and TradingView preparation

Install TradingView Desktop for the 9222 bridge and signed Google Chrome for the
9333 fixed capture. Use dedicated profiles only; never use a personal browser
profile. Start TradingView Desktop with its reviewed
`scripts\launch_tv_debug.bat` (or its executable with
`--remote-debugging-port=9222`). Start Chrome separately for 9333:

```powershell
# Operator launches this interactively, then signs in to TradingView manually.
& "$env:ProgramFiles\Google\Chrome\Application\chrome.exe" --remote-debugging-address=127.0.0.1 --remote-debugging-port=9333 --user-data-dir=C:\Users\<user>\ChromeCDP9333
```

Login, saved layouts, study subscriptions and TradingView alerts are operator
actions. Do not ask Codex or Project A services to click, type, navigate, save
layouts, edit Pine, or create alerts. Verify the approved layouts manually:

| Port | Required layouts / role |
|---|---|
| 9333 | `cpPWuLlN` (5m/1m), `avpCVaw2` (30m/15m), `pNqcbOmu` (4H/D/W), `n9qjfufV` (DXY 15m), `YclFo8Ax` (XAU 5s standard candles) |
| 9222 | dedicated TradingView Desktop state; exact target/profile must be re-verified before every read |

### Connect Codex to the 9222 MCP

In the ChatGPT/Codex desktop app open **Settings → MCP servers → Add server**.
Choose **STDIO**, name it `tradingview-9222`, use command `node`, and set the
argument to `C:\TradingSys\vendor\tradingview-mcp\src\server.js`. Save and
restart the app. In a new task, use `/mcp` and run `tv_health_check`; then run
`chart_get_state` and confirm the exact account, target, symbol, feed and
timeframe before any evidence read. The CLI equivalent is:

```powershell
codex mcp add tradingview-9222 -- node C:\TradingSys\vendor\tradingview-mcp\src\server.js
codex mcp list
```

Prefer the desktop settings path when `codex.exe` is unavailable from the
integrated terminal. Configure a read-only allowlist for ordinary evidence
work. Mutation-capable tools (`chart_set_*`, pane/layout/tab, Pine, alert,
drawing, replay and generic UI tools) remain disabled. A later dedicated
multi-symbol capture profile may enable only `chart_set_symbol` and
`chart_set_timeframe` with per-call approval, post-mutation identity
verification and no use of the personal/live-layout profile.

The two Project A skills live in `.agents\skills\tradingview-mcp-evidence` and
`.agents\skills\tradingview-screenshot-evidence`. Codex discovers repo-scoped
skills automatically; restart Codex only if they do not appear. The MCP skill
owns structured numeric validation. The Screenshot skill owns visual context
and must return `UNVERIFIED` unless the frame has both required render
attestations; a local capture time alone is never freshness evidence.

For the XAU compatibility profile, LIQ V2 revision 9 on 5m is the sole Case
creator and post-LIQ Renko V3 E1 on 5s is the incremental trigger. A Swing or
Position profile may declare W/D/4H/1H/15m/5m/1m/5s roles independently; it
does not require all eight. An alert must match an enabled, hash-pinned profile
before it can reach a live Case path. The initial AMEX:SPY Swing profile is
disabled and temporary-shadow-only.

Alert URLs are changed only after Jones approval.
ngrok is an external ingress exposure: install/login/configure it manually,
bind only the approved Project A ingress route, record the resulting URL in
TradingView manually, and never place ngrok credentials or endpoint URLs in
this repository. Confirm no legacy M0 webhook is started.

## 3. Windows credentials and local services

The capture secret is the current-user Generic Credential `ProjectA/CaptureToken`.
It must never enter `.env`, a command line, persistent environment, Git, chat,
or a copied config. The ingress secret is separately managed as `ProjectA/IngressToken`.

```powershell
Set-Location C:\TradingSys\trading-auto
py -3.11 -m project_a_capture_service.secure_launcher status
# Only if status says missing and Jones has authorised initial creation:
py -3.11 -m project_a_capture_service.secure_launcher create
```

The normal launcher supplies the token only to child processes:

```powershell
py -3.11 -m project_a_capture_service.secure_launcher launch
py -3.11 -m project_a_capture_service.secure_launcher unauthenticated-health
py -3.11 -m project_a_capture_service.secure_launcher authenticated-health
py -3.11 -m project_a_capture_service.secure_launcher runtime-attestation
```

Do not start the capture service directly with a token-bearing environment.
Confirm exactly one loopback 8765 listener before launching dependent workers.
The service provides two fixed read-only MCP tools: capture and outcome snapshot.

Start the Case-only ingress only after setting the dedicated Case DB path and
creating its current-user credential:

```powershell
$env:PROJECT_A_DB='C:\TradingSys\trading-auto\storage\project_a_case.db'
py -3.11 -m project_a_ingress.activation create       # first install only
py -3.11 -m project_a_ingress                         # separate terminal
py -3.11 -m project_a_ingress.activation probe
```

`probe` must report `ingress_probes_passed`; `/docs` remains 404 and malformed
or unauthenticated input must fail closed. The existing ingress credential is a
transport boundary, not an AI API key. Never paste it into logs or this runbook.

Resolve exactly one loopback 8765 listener PID and launch the provider-disabled
analysis worker through the credential-aware launcher:

```powershell
$capture=@(Get-NetTCPConnection -State Listen -LocalPort 8765)
if($capture.Count -ne 1 -or $capture[0].LocalAddress -ne '127.0.0.1'){throw 'capture identity failed'}
py -3.11 -m project_a_capture_service.secure_launcher launch-worker --capture-pid $capture[0].OwningProcess
py -3.11 -m project_a_analysis.cli --db $env:PROJECT_A_DB health
```

Provider remains disabled unless a separate owner activation gate is satisfied.
The legacy 1R/24h outcome worker applies only to the XAU intraday compatibility
profile. Swing/Position V2 has nullable TP/expiry and must not be processed by
that worker. Output dispatcher, Telegram, Notion, MT5, broker and orders require
their own approval and must not be assumed enabled by this runbook.

## 4. Read-only preflight, health, recovery

Safe checks: repository revision, Python/Node versions, listener identity,
credential status, authenticated health, worker CLI health, and SQLite
`PRAGMA quick_check` on an explicitly authorised non-live copy. A CDP preflight
is read-only but accesses existing browser state; perform it only with explicit
authorisation:

```powershell
py -3.11 -m project_a_capture_service preflight
py -3.11 -m project_a_analysis.cli --db C:\path\to\approved-case.db health
py -3.11 -m project_a_analysis.cli --db C:\path\to\approved-case.db audit --limit 50
```

Recovery sequence: stop at the first failed identity/health check; preserve logs
and append-only evidence; identify the exact loopback process; obtain Jones
approval before stop/restart; restart capture first, re-attest its PID, then
worker/outcome worker. Never delete the credential as routine recovery, never
delete SQLite/WAL files, and never run migration against an unknown database.

## 5. Clean versus migrate

| Situation | Allowed action |
|---|---|
| New AI PC / test | create a fresh temporary or expressly authorised new Case DB; run focused tests |
| Existing approved Case DB | backup, verify exact path and schema, then use the managed application migration only under owner approval |
| Historical `storage/project_a.db` | inspect only; no Case schema/migration/writes |
| Unrecognised or partial schema | stop; do not repair manually; escalate with `sqlite_master`, schema-meta and `quick_check` evidence |

## 6. Manual Codex simulation

For isolated acceptance only:

```powershell
uv run --python 3.11 --with-requirements requirements.txt python -m project_a_simulation.e1_acceptance
```

It uses an OS-temporary DB and no listener/network/provider/capture/output. Its
`MANUAL_CODEX_SIMULATION` labels must never be sent to TradingView, ingress, or
the active Case DB.

## 7. Acceptance matrix

| Gate | Required evidence | Pass condition |
|---|---|---|
| Source | pinned repo/vendor revision, Python 3.11, Node 18+ | exact versions recorded |
| Security | dedicated CDP profiles; 8765 loopback; Credential Manager status | no token exposure; identity checks pass |
| TradingView | manual login, exact layouts/studies/alerts and 9222 `tv_health_check` | identity attested, then authorised read-only preflight passes |
| Capture | unauthenticated rejection + authenticated health + two-tool inventory | no browser mutation; plan/identity exact |
| Case | dedicated DB only, migration/quick_check when authorised | historical DB untouched |
| Workers | health/heartbeat, provider disabled by default | no provider/order/output side effect |
| Simulation | temporary-DB manual simulation | expected LIQ + E1 chain, no runtime effect |
| Non-XAU | disabled hash-pinned shadow profile in OS temp DB | no XAU Case/capture/output contamination |
| Recovery | documented stop/escalate/re-attest sequence | no destructive repair or credential deletion |

Record the command, UTC time, operator, revision, result and any approval in the
approved operational log. A green preflight is not permission to trade or
enable external delivery.

## 8. Setup references

- OpenAI Codex MCP configuration: <https://learn.chatgpt.com/docs/extend/mcp>
- OpenAI Codex skills: <https://developers.openai.com/plugins/concepts/skills>
- Reviewed TradingView bridge provenance: `C:\TradingSys\vendor\tradingview-mcp\VENDOR.md`
- Project A fixed capture details: `docs\project_a\READ_ONLY_CAPTURE_SERVICE_RUNBOOK.md`
