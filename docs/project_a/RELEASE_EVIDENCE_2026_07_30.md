# Project A V1 release evidence — 2026-07-30

## Verdict

Project A V1 source is complete and its controlled Shadow vertical slice is
proven. The core runtime is deployed on loopback. Live Sol/Terra API activation
is pending owner-supplied credentials and explicit billing confirmation.

This release has no broker, MT5, authentication product, or order-placement
surface. It remains analysis, notification, and hypothetical-outcome software.

## Exact code and tests

- Deployed code revision:
  `6f04966d875b1e2c961f1e3e3c75b4ec73954638`
- Full regression result: `946 passed, 1 skipped`
- Capture plan: `project_a.capture_plan/1.7`
- Exact MCP tools: `project_a_capture_snapshot` and
  `project_a_outcome_snapshot`
- 9222 preflight manifest SHA-256:
  `5a6ce527293aed4e8a7f258df97260c2ce059d46feabc5c570e327f63467e87d`

## Controlled vertical slice

Evidence index:
`C:\Users\jones.w\AppData\Local\Temp\project-a-canary\canary-20260730-084804\evidence_index.json`

Evidence index SHA-256:
`B6BBB8607F68DF21E58DC198AE9BE64C7973FD854B3C0D214A8FDF53C587906E`

The canary proved, under controlled inputs:

- Baseline persisted to completion.
- Material E1 persisted to completion.
- One independent 1R candidate was created and polled through the real
  authenticated read-only outcome MCP surface.
- Baseline and E1 each created durable Telegram and Notion destinations.
- Replay was deduplicated.
- Audit-chain verification passed.
- Capture child processes and temporary ports were released.
- Provider network, external outputs, broker access, and order placement were
  disabled.

The canary labels are authoritative:
`CONTROLLED_CANARY`, `NOT_NATURAL_MARKET_EVIDENCE`,
`NOT_RELEASE_ACCEPTANCE`, `PROVIDER_NETWORK_DISABLED`, `OUTPUTS_DISABLED`,
`BROKER_DISABLED`, and `ORDER_PLACEMENT_DISABLED`.

## Production runtime deployment

The following processes were verified alive after deployment:

| Component | PID | Boundary |
|---|---:|---|
| Case ingress | 28444 | `127.0.0.1:8000`, authenticated |
| Capture MCP | 68488 | `127.0.0.1:8765`, authenticated |
| Analysis worker | 79800 | provider fail-closed |
| Durable-output worker | 73128 | Telegram + Notion configured |
| 1R outcome worker | 77480 | read-only 5s evidence |

Chrome CDP evidence processes on ports 9222 and 9333 remained running and were
not replaced.

Runtime verification:

- Analysis database `PRAGMA quick_check`: `ok`
- Capture-audit database `PRAGMA quick_check`: `ok`
- Analysis worker loaded revision:
  `6f04966d875b1e2c961f1e3e3c75b4ec73954638`
- Analysis worker heartbeat: healthy, no error, provider disabled
- Unauthenticated `/alert`: `401`
- `/docs`: `404`
- Production data preserved: 35 producer events, 3 Cases, 3 historical
  analysis jobs, zero fabricated analysis results

## Backup before runtime replacement

Backup directory:
`storage/backups/project-a-runtime-20260730-1850`

| File | SHA-256 |
|---|---|
| `project_a_case.db` | `32AD8F9657770018BAEFB61461F60BFDB89E646BC25DD667FA4EF0BD739DE73A` |
| `project_a_capture_service.db` | `41E404E9CA77C5553B3B4725C99CD17C7AC8319A1D7F00FE69DC46ED7C5CC6CF` |

Both backups passed SQLite integrity checks with zero foreign-key violations.

## Activation condition

No `OPENAI_API_KEY` and no
`PROJECT_A_OPENAI_BILLING_CONFIRMED=1` were present at deployment. The worker
therefore correctly made zero paid provider calls. Sol Baseline, Terra
incremental E1, and the one bounded Sol review path are implemented but cannot
be honestly claimed as live until those owner-controlled values are supplied.

After activation, the next natural LIQ Case must be observed through Baseline,
material E1, Telegram, Notion Call Log, and the 24-hour hypothetical outcome.
That observation should be appended here; it must not rewrite this controlled
release evidence.
