# Project: trading-auto — active Project A authority

Follow [docs/project_a/CURRENT_AUTHORITY.md](docs/project_a/CURRENT_AUTHORITY.md)
and the approved additive decisions in
[docs/project_a/OWNER_DECISIONS_2026_08_03.md](docs/project_a/OWNER_DECISIONS_2026_08_03.md).

Project A is a read-only durable XAUUSD Case flow and Console. Only confirmed
`LIQ_V2` revision `9` `LIQ_TOUCH` creates a Case; only post-LIQ `RENKO_E1`
queues incremental review. Numeric level facts come solely from the immutable
LIQ canonical event/Case facts. TradingView Liquidity Levels V2 is used only
for exact-study presence and screenshot confirmation. HPA, `SNR_HPA`, and an
independent SNR level model are forbidden from the active Case path.

That paragraph defines the deployed XAU intraday compatibility path, not the
whole future product. Additive Market Profile/Position V2 work uses only the
timeframe vocabulary `W,D,4H,1H,15m,5m,1m,5s`. Swing/Position profiles have no
forced TP or expiry. Non-XAU profiles remain disabled, profile/hash-pinned,
temporary-shadow-only until separately certified and activated; they must not
enter the XAU Case, capture, provider, output, or legacy 1R/24h outcome path.
Manual Codex simulations use only OS-temporary databases and must remain
labelled simulation evidence.

M0 is **QUARANTINED / PARKED / NON-AUTHORITATIVE / NOT PART OF ACTIVE PROJECT
A**. Preserve its source, but do not use or start its port-8000 webhook,
analysis/prompt/configuration, notifications, or outputs through Project A.

Active topology: capture service `127.0.0.1:8765`, approved Chrome CDP 9333,
optional supplemental 9222 only when expressly planned, 4999 test-only,
`storage/project_a_case.db` with managed `project_a_case_*` schema.
`storage/project_a.db` is historical pre-Case read-only evidence and must never
receive Case schema or Case writes. Provider remains disabled without its
separate activation gate. Durable Telegram/Notion outbox source exists, but no
simulation may dispatch it. MT5, broker, live execution, and orders are
forbidden.

Use `.agents/skills/tradingview-mcp-evidence` for structured numeric evidence
and `.agents/skills/tradingview-screenshot-evidence` for visual evidence.
Screenshot pixels never replace numeric authority and remain `UNVERIFIED`
unless the frame has valid pre/post render attestations; a local capture time
alone is insufficient.

Never claim Integrated, Validated, Operating, or `VERTICAL_SLICE_PROVEN`
without fresh runtime evidence. Use Python 3.11 and run focused tests plus the
full suite after changes.
