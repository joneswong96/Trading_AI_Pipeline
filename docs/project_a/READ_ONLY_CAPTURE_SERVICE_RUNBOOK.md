# Project A Read-Only Capture Service

> **Phase 1A database boundary:** these are future startup instructions only.
> The active Case DB is `storage/project_a_case.db`; `storage/project_a.db` is
> historical pre-Case evidence and must not be initialized, migrated, or used by
> current Case worker/Console/CLI paths.

The service binds only `127.0.0.1`, connects only to the already-running production
Chrome endpoint `http://127.0.0.1:9333`, and exposes exactly two MCP tools:
`project_a_capture_snapshot` for Baseline/E1 evidence and
`project_a_outcome_snapshot` for bounded confirmed 5s outcome bars. It never
launches, navigates, focuses, clicks, types,
changes chart state, opens Pine/alerts, or accepts caller-supplied browser operations.

## Set safe local configuration

The capture token is a user-scoped Windows Credential Manager Generic
Credential. It is never placed in a shell environment, `.env` file, command
line, repository file, log, or chat transcript. The secure launcher reads it
only to construct the child capture-service environment.

Run from PowerShell. The `create` command generates one token in memory and
creates it only when the target is absent; it never overwrites an existing
credential:

```powershell
$runtime='C:\Users\jones.w\TradingSys\trading-auto'
Set-Location $runtime
$env:PROJECT_A_DB="$runtime\storage\project_a_case.db"
$env:PROJECT_A_MCP_SERVER_URL='http://127.0.0.1:8765/mcp'
$env:PROJECT_A_MCP_CAPTURE_TOOL='project_a_capture_snapshot'
Remove-Item Env:OPENAI_API_KEY -ErrorAction SilentlyContinue
Remove-Item Env:PROJECT_A_OPENAI_MODEL -ErrorAction SilentlyContinue
Remove-Item Env:PROJECT_A_OPENAI_BILLING_CONFIRMED -ErrorAction SilentlyContinue
py -3.11 -m project_a_capture_service.secure_launcher status
py -3.11 -m project_a_capture_service.secure_launcher create
```

The fixed target is `ProjectA/CaptureToken`. Deletion is deliberately available
only as the separately explicit `secure_launcher delete` command; do not use it
as part of normal activation. The secure launcher supplies the token only to
the child environment of the capture service and, separately, to the child
environment of the Case worker that invokes the authenticated loopback MCP
tool. It never places the token in the parent shell, command line, repository,
or persistent environment. Restart the worker through the same launcher after
replacing the capture service so its listener-PID attestation is current.

## Start and verify capture service

Start only through the credential-aware launcher. It uses the installed Python
runtime directly and does not create or update `uv.lock`:

```powershell
py -3.11 -m project_a_capture_service.secure_launcher launch
```

Authenticated health and exact MCP schema check:

```powershell
py -3.11 -m project_a_capture_service.secure_launcher unauthenticated-health
py -3.11 -m project_a_capture_service.secure_launcher authenticated-health
py -3.11 -m project_a_capture_service.secure_launcher runtime-attestation
```

The first command must report `authentication_rejected`; the second must report
`authenticated_health_ok`. Neither makes a capture request. A browser preflight
uses CDP page scripts and screenshot operations, so perform it only when that
separate activity is explicitly authorised.

`runtime-attestation` prints only the service's startup-captured Git revision;
it does not print or persist the capture token.

Read-only production 9333 preflight (separate authorization required):

```powershell
uv run --python 3.11 --with-requirements requirements.txt python -m project_a_capture_service preflight
```

Inspect capture failures and verify the append-only audit chain:

```powershell
uv run --python 3.11 --with-requirements requirements.txt python -m project_a_capture_service audit --limit 50
uv run --python 3.11 --with-requirements requirements.txt python -m project_a_analysis.cli --db $env:PROJECT_A_DB jobs --status PENDING_CAPTURE
uv run --python 3.11 --with-requirements requirements.txt python -m project_a_analysis.cli --db $env:PROJECT_A_DB jobs --status TECHNICAL_FAILURE
```

Verify the service listener is loopback-only:

```powershell
Get-NetTCPConnection -State Listen -LocalPort 8765 | Select-Object LocalAddress,LocalPort,OwningProcess
```

The only accepted address is `127.0.0.1`. Resolve and verify the exact listener
before stopping it; refuse to act if the listener is missing, duplicated, bound to
another address, or is not the capture-service process:

```powershell
$captureListeners=@(Get-NetTCPConnection -State Listen -LocalPort 8765 -ErrorAction SilentlyContinue)
if($captureListeners.Count -ne 1 -or $captureListeners[0].LocalAddress -ne '127.0.0.1'){throw 'Capture listener identity is unsafe'}
$captureLeaf=Get-CimInstance Win32_Process -Filter "ProcessId=$($captureListeners[0].OwningProcess)"
if($captureLeaf.Name -ne 'python.exe' -or $captureLeaf.CommandLine -notmatch 'project_a_capture_service'){throw 'Capture process identity is unsafe'}
Stop-Process -Id $captureLeaf.ProcessId
if($captureProcess -and (Get-Process -Id $captureProcess.Id -ErrorAction SilentlyContinue)){
  $captureLauncher=Get-CimInstance Win32_Process -Filter "ProcessId=$($captureProcess.Id)"
  if($captureLauncher.CommandLine -notmatch 'project_a_capture_service'){throw 'Capture launcher identity is unsafe'}
  Stop-Process -Id $captureProcess.Id
}
py -3.11 -m project_a_capture_service.secure_launcher launch
$captureDeadline=[DateTime]::UtcNow.AddSeconds(30)
do {
  $captureListeners=@(Get-NetTCPConnection -State Listen -LocalPort 8765 -ErrorAction SilentlyContinue)
  if($captureListeners.Count -eq 1){break}
  Start-Sleep -Milliseconds 100
} while([DateTime]::UtcNow -lt $captureDeadline)
if($captureListeners.Count -ne 1 -or $captureListeners[0].LocalAddress -ne '127.0.0.1'){throw 'Capture service did not establish one loopback listener'}
$env:PROJECT_A_CAPTURE_SERVER_PID=[string]$captureListeners[0].OwningProcess
```

## Start provider-disabled Analysis Worker

```powershell
py -3.11 -m project_a_capture_service.secure_launcher launch-worker --capture-pid $env:PROJECT_A_CAPTURE_SERVER_PID
uv run --python 3.11 --with-requirements requirements.txt python -m project_a_analysis.cli --db $env:PROJECT_A_DB health
```

The latest worker row must show `provider_enabled: 0`. Do not configure a model,
billing approval, or `OPENAI_API_KEY` during capture-service activation.

## Start the outcome worker

The outcome worker shares the vault-only capture token, pins the same exact 8765
listener PID, and stays disabled unless launched through this explicit command:

```powershell
py -3.11 -m project_a_capture_service.secure_launcher launch-outcome-worker --capture-pid $env:PROJECT_A_CAPTURE_SERVER_PID
```

It polls at 60 seconds, makes one fixed read-only snapshot per cycle regardless
of the number of open candidates, and writes only durable hypothetical outcome
evidence to `project_a_case.db`. It does not call AI, Telegram, Notion, MT5,
broker, or orders.

Capture integrity failures use durable exponential backoff and are quarantined
as `TECHNICAL_FAILURE` after five failed attempts, preventing one bad capture
from creating a tight loop or permanently starving later pending work.

## Fixed security boundary

- HTTP body maximum: 65,536 bytes.
- One analysis capture at a time; four analysis-capture calls per minute maximum.
- Outcome snapshots have an independent six-calls-per-minute maximum.
- Baseline: exactly five PNGs, 20 MiB total maximum.
- E1 delta: exactly two PNGs, 8 MiB total maximum.
- Fixed CDP operations: `Runtime.evaluate` with one repository-hashed read-only
  script and `Page.captureScreenshot`; all other methods are rejected.
- Fixed layouts: `cpPWuLlN`, `avpCVaw2`, `pNqcbOmu`, `n9qjfufV`, `YclFo8Ax`.
- Missing, duplicate, stale, wrong-account, wrong-symbol/feed/timeframe/layout,
  non-candle, changed-state, or hash-conflicting evidence fails closed.
