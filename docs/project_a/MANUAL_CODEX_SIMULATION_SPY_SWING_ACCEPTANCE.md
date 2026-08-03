# MANUAL_CODEX_SIMULATION — disabled AMEX:SPY Swing acceptance

Run only as a local developer proof:

```powershell
uv run --python 3.11 --with-requirements requirements.txt python -m project_a_simulation.spy_swing_acceptance
```

The command creates an OS-temp-only database and routes one pinned
`AMEX:SPY`/`1H` `LIQ_V2` revision-9 shadow alert through the existing
profile-aware raw adapter. The disabled profile can record only the immutable
shadow identity ledger. It creates no XAU Case, research request, capture,
provider call, screenshot/MCP request, output, or market analysis.

It then creates a separate Position V2 LONG with `CODEX_SIMULATION` origin,
asserts `target_price` and `expiry_time` are null, closes it with the same
origin, and repeats that close idempotently. This is not a TradingView alert or
certification to enable SPY in production.
