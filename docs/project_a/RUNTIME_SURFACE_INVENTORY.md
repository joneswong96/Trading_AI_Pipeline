# Project A Runtime Surface Inventory

Inventory basis: OS process metadata, parent-process metadata, Windows listener
metadata, repository source, and the persisted job request. No browser/CDP
endpoint, page, DOM, rendered content, screenshot, credential store, or request
body was accessed for this inventory.

## Runtime snapshot

| Surface | PID/process | executable and command (secrets redacted) | parent/start | listener/state | purpose |
|---|---|---|---|---|---|
| Capture service | 43364 `python.exe` | `C:\Program Files\Python311\python.exe -m project_a_capture_service serve` | parent 42852; 2026-07-27 12:05:15 | `127.0.0.1:8765`, LISTEN | fixed Project A plan-1.5 capture boundary |
| Case worker | 61088 `python.exe` | `C:\Program Files\Python311\python.exe -m project_a_analysis.worker --db <repo>\storage\project_a_case.db --poll-seconds 15` | parent 29376; 2026-07-28 10:17:08 | no listener observed | durable capture/job worker; provider-disabled by Project A runtime policy |
| Legacy ingress | none observed | none | n/a | no `127.0.0.1:8000` listener | retired |
| ngrok | none observed | none | n/a | no ngrok process/listener observed | stopped |

All listed processes run as the current interactive Windows user (`jones.wong`)
where owner metadata was available. No matching Project A scheduled task or
startup entry was found. A matching service `CaptureService_406d93` exists but
was observed `Stopped`, `Manual`, with the generic `svchost.exe` service host;
it is not an active Project A listener owner.

## Chrome/Chromium process surfaces

The OS snapshot contained 37 `chrome.exe` processes and no `chromium.exe`
process. Every Chrome child inherited one of these three roots:

| root PID | profile/user-data-dir | debugging port | start time | command purpose from metadata |
|---:|---|---:|---|---|
| 26696 | `C:\Users\jones.w\AppData\Local\ChromeCDP` | 9222 | 2026-07-14 17:27:10 | Chrome root with TradingView chart URLs; ordinary-vs-Project-A human use cannot be established from metadata alone |
| 60020 | `C:\Users\jones.w\ChromeCDP9333` | 9333 | 2026-07-15 09:43:55 | Chrome root launched with the five fixed Project A layout URLs; this is the capture-approved 9333 profile by command-line/configuration evidence |
| 10700 | `C:\Users\jones.w\AppData\Local\ProjectA\ProjectA-XAUUSD-4999` | 4999 | 2026-07-17 12:04:13 | separate Project A XAUUSD profile; not the capture service endpoint |

Observed Chrome PIDs (including roots and children):

`5668, 10700, 13512, 23972, 25352, 26552, 26696, 27908, 31796, 37568,
41632, 45020, 45388, 47748, 49844, 56884, 57004, 60020, 61256, 65512,
67780, 67952, 69032, 72056, 72700, 74248, 74688, 74888, 75224, 75940,
76260, 76676, 78872, 80636, 81024, 81444, 81696`.

Child metadata showed the corresponding `--user-data-dir` and inherited debug
port for each process. Port 9222 was owned by root PID 26696 and port 9333 by
root PID 60020; both listeners were loopback-only. No inference about tabs,
DOM, chart identity, indicator settings, or credential visibility is made.

The capture service is capable, by source contract, of receiving structured
read results and PNG bytes from its fixed capture client and storing them under
the configured capture database/artifact roots. It must never receive a
credential or settings-panel content. OS metadata cannot prove whether a page
currently contains a credential. The 9222/9333 roots were started by an
external parent PID; the exact human/launcher origin is unknown without
additional startup telemetry. Previous DOM inspection could only be attributed
to the configured CDP endpoint by configuration, not proved from this metadata.

## CDP risk judgement

An unauthenticated loopback CDP port is a material risk even when it is not
publicly routed: any local process running as the user can attach and inspect
pages, read page content, or drive the browser. The minimum safe structural
change is a dedicated capture-only browser profile with no credential-bearing
TradingView page, no ordinary browsing, a launcher-owned lifecycle, and OS
ACL/firewall restrictions for the CDP port. Credential entry must occur in a
separate browser/profile that is never attached to the capture port. This
inventory does not implement that change.

## Repository-authoritative required chart identity

Plan version: `project_a.capture_plan/1.5`; frozen LIQ baseline plan hash:
`1c8d90fd8e163147abd04faca746eb3959a88b39e675b81231d77f9d2ba1c10b`.

| layout | timeframe | exact expected chart type |
|---|---|---|
| `cpPWuLlN` | `1m` | `volume_candles` — TradingView label: **Volume candles** |
| `cpPWuLlN` | `5m` | `standard_candles` — TradingView label: **Candles** |
| `avpCVaw2` | `15m` | `standard_candles` — TradingView label: **Candles** |
| `avpCVaw2` | `30m` | `standard_candles` — TradingView label: **Candles** |
| `pNqcbOmu` | `4H` | `volume_candles` — TradingView label: **Volume candles** |
| `pNqcbOmu` | `D` | `volume_candles` — TradingView label: **Volume candles** |
| `pNqcbOmu` | `W` | `volume_candles` — TradingView label: **Volume candles** |
| `n9qjfufV` | `15m` | `standard_candles` — TradingView label: **Candles** |
| `YclFo8Ax` | `5s` | `standard_candles` — TradingView label: **Candles** |

The accepted R4 success job `job_9f928ec24acd2e9b704ff212c2de8878` recorded
the same nine layout/timeframe/type requirements as failed job
`job_d9747730e242d92b64240a6fc23857ab`; the plan requirements are identical.
The validator maps chart type `1` to `standard_candles` and `19` to
`volume_candles`, and fails closed with `CHART_TYPE_MISMATCH` on any difference.

## Browser-observation boundary and unknowns

Current observed chart type, symbol, interval, indicator presence, input-panel
visibility, and whether a screenshot would record an auth input are **unknown**.
Determining them requires browser/CDP/page/DOM access, which is expressly
forbidden in this window. No MATCH/MISMATCH table is asserted from metadata
alone. The owner checklist above is the exact non-programmer identity to set
and verify manually.

## Recovery design (not executed)

The approved recovery would be an owner-authorized append-only transition of
the existing `job_d9747730e242d92b64240a6fc23857ab` from terminal capture failure
back to one pending-capture claim, after the chart identity is corrected and
the capture boundary is independently approved. It would use the same stored
event `evt1_45d597fe787ae483e5b7a1d12d2dd60af49a5d94f15f28869f14579ae129c46a`,
the same Case, the same persisted request context and request hash, and the
same campaign state. It must create no new receipt, event, Case, or campaign
slot and must not replay the natural ingress event.

It does not require ingress, ngrok, TradingView alert mutation, or a live
ingress credential. It does require the already-running capture service/worker
and a safe, owner-approved capture browser state. No recovery command was run;
the current repository exposes inspection and retry/quarantine primitives but
no unattended terminal-job recovery authorization.
