# Project: trading-auto — active Project A authority

Follow [docs/project_a/CURRENT_AUTHORITY.md](docs/project_a/CURRENT_AUTHORITY.md).

Project A is a read-only durable XAUUSD Case flow and Console. Only confirmed
`LIQ_V2` revision `9` `LIQ_TOUCH` creates a Case; only post-LIQ `RENKO_E1`
queues incremental review. Numeric level facts come solely from the immutable
LIQ canonical event/Case facts. TradingView Liquidity Levels V2 is used only
for exact-study presence and screenshot confirmation. HPA, `SNR_HPA`, and an
independent SNR level model are forbidden from the active Case path.

M0 is **QUARANTINED / PARKED / NON-AUTHORITATIVE / NOT PART OF ACTIVE PROJECT
A**. Preserve its source, but do not use or start its port-8000 webhook,
analysis/prompt/configuration, notifications, or outputs through Project A.

Active topology: capture service `127.0.0.1:8765`, approved Chrome CDP 9333,
optional supplemental 9222 only when expressly planned, 4999 test-only,
`storage/project_a_case.db` with managed `project_a_case_*` schema.
`storage/project_a.db` is historical pre-Case read-only evidence and must never
receive Case schema or Case writes. Provider,
Telegram, Notion, writers, MT5, broker, and orders are disabled.

Never claim Integrated, Validated, Operating, or `VERTICAL_SLICE_PROVEN`
without fresh runtime evidence. Use Python 3.11 and run focused tests plus the
full suite after changes.
