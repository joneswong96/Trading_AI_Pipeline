# Project A runtime surface inventory

Observed from the canonical repository and live local runtime on 2026-07-29.
This is an operational inventory, not an authorization to start ingress,
ngrok, TradingView alerts, providers, or outputs.

## Port authority

| Port | Actual role | Plan-1.5 use |
|---|---|---|
| `8765` | Authenticated, loopback-only Project A capture MCP service | Worker calls its one fixed tool, `project_a_capture_snapshot`. |
| `9333` | Approved Chrome CDP profile | The service both reads fixed TradingView state and captures every baseline PNG here. |
| `9222` | Optional DXY-1m request identity | Never connected by the plan-1.5 capture service; its optional read is recorded unavailable. |
| `8000` | Project A Case-only ingress when explicitly Owner-authorized | Currently stopped in this inventory. Legacy `ingest.webhook_server` remains quarantined. |

The capture backend allowlists only `Runtime.evaluate` and
`Page.captureScreenshot` against `9333`; it never connects to 9222. The frozen
plan selects views only for source port 9333. See
`project_a_capture_service/cdp.py`, `project_a_capture_service/plans.py`, and
`project_a_capture_service/capture.py`.

## Observed runtime snapshot

| Component | Observed process/start | State |
|---|---|---|
| Capture service | PID `29444`; `python -m project_a_capture_service serve`; 2026-07-29 15:13:35 Australia/Sydney | one `127.0.0.1:8765` listener |
| Case worker | PID `56776`; `python -m project_a_analysis.worker --db …project_a_case.db --poll-seconds 15`; 2026-07-29 15:13:38 Australia/Sydney | provider-disabled; no listener |
| 9333 Chrome | PID `60020`; profile `C:\Users\jones.w\ChromeCDP9333`; 2026-07-15 09:43:55 Australia/Sydney | one loopback listener |
| 9222 Chrome | PID `26696`; profile `C:\Users\jones.w\AppData\Local\ChromeCDP`; 2026-07-14 17:27:10 Australia/Sydney | one loopback listener |
| Ingress/ngrok | none observed | no port-8000 listener |

Secure-launcher health output at the snapshot was
`authentication_rejected`, then `authenticated_health_ok`. The worker health
row for PID `56776` recorded `provider_enabled: 0`.

## Read-only 9333 discovery

Discovery used the production CDP backend's fixed read script only; it did not
run preflight, take screenshots, navigate, focus, click, type, or mutate a
chart. The first four layouts resolved once. `YclFo8Ax` resolved twice.

| layout | observed panes | target count | result |
|---|---|---:|---|
| `cpPWuLlN` | XAUUSD 5m type 19; XAUUSD 1m type 19 | 1 | types match `volume_candles` |
| `avpCVaw2` | XAUUSD 30m type 1; XAUUSD 15m type 1 | 1 | types match `standard_candles` |
| `pNqcbOmu` | XAUUSD 4H, D, W type 19 | 1 | types match `volume_candles` |
| `n9qjfufV` | DXY 15m type 1 | 1 | type matches `standard_candles` |
| `YclFo8Ax` | XAUUSD 5s type 1 on each target | 2 | fail closed: target ambiguity |

The target ambiguity occurs before a target can be selected. Its durable
failure detail is therefore `stage=target_selection`,
`timeframe=not_reached`, `expected_target_count=1`, and the observed target
count; it is not a chart-type mismatch.

## Lifecycle and health

Start the capture service only through the credential-aware launcher:

```powershell
py -3.11 -m project_a_capture_service.secure_launcher launch
py -3.11 -m project_a_capture_service.secure_launcher unauthenticated-health
py -3.11 -m project_a_capture_service.secure_launcher authenticated-health
py -3.11 -m project_a_capture_service.secure_launcher runtime-attestation
```

After verifying its sole loopback listener PID, start the worker through the
same launcher:

```powershell
py -3.11 -m project_a_capture_service.secure_launcher launch-worker --capture-pid <verified-8765-pid>
py -3.11 -m project_a_analysis.cli --db C:\Users\jones.w\TradingSys\trading-auto\storage\project_a_case.db health
```

Stop only an identity-verified PID with `Stop-Process -Id <pid>`. The capture
service must start before the worker. The already-running 9333 profile is
needed only when an actual capture starts; 9222 is not a dependency. Ingress,
if separately authorized, starts last with `py -3.11 -m project_a_ingress` and
must bind only `127.0.0.1:8000`.

The service health response and worker health table expose `loaded_revision`.
Each value is captured at that process's startup, so a PID/start time and its
revision can distinguish an old binary from the current checkout without
disclosing a credential.

## Hazards and unknowns

- `python -m project_a_capture_service preflight` is a real capture operation:
  it runs CDP reads, writes five screenshots and an audit record. It is not a
  harmless readiness probe.
- `py -m capture.tv9333 --ensure` is quarantined legacy tooling and mutates
  chart type. Do not use it for Project A evidence.
- **UNKNOWN:** who originally launched the 9222 and 9333 roots. Their original
  parent processes are gone; launcher telemetry or a scheduled-task record
  would settle it.
- **UNKNOWN without CDP contact:** current login state, page readiness,
  indicator visibility, and whether a page can expose a credential-shaped
  value. A bounded, authorized capture read is the only evidence source for
  those facts.
- **UNKNOWN:** whether any non-Project-A tool still actively uses 9222.
  Project A plan-1.5 does not.
