# Project A additive profile release evidence — 2026-08-03

Status: **SOURCE VALIDATED / MANUAL_CODEX_SIMULATION VALIDATED / NOT A LIVE
SWING OR NATURAL-RENKO CERTIFICATION**.

## Delivered

- Separate repo-scoped TradingView MCP numeric-evidence and Screenshot
  visual-evidence skills under `.agents/skills`.
- Screenshot freshness split into numeric `FRESH`, visual `UNVERIFIED`, and
  overall `MIXED`; historical captures are not rewritten.
- Profile schema `project_a.market_profile/1` with exact timeframe vocabulary
  `W,D,4H,1H,15m,5m,1m,5s`.
- Additive Position V2 lifecycle with null TP/expiry for Swing/Position and
  append-only close evidence.
- Disabled, profile-ID/SHA-pinned AMEX:SPY 1H shadow intake that is restricted
  to OS-temporary databases with zero downstream eligibility.
- One AI-PC bootstrap/operations runbook covering the 8765 fixed evidence
  service, the pinned 9222 TradingView MCP bridge, Codex MCP/skill setup,
  credentials, ingress, workers, simulation, health, recovery and acceptance.

## Provider-free acceptance receipts

`python -m project_a_simulation.e1_acceptance` passed:

- one authenticated LIQ Case;
- one post-LIQ Renko V3 E1 observation and projection;
- `e1_count=1`;
- one `E1_DELTA` job in `PENDING_CAPTURE`;
- duplicate replay deduped;
- provider not called and outputs not dispatched.

`python -m project_a_simulation.spy_swing_acceptance` passed:

- one pinned disabled AMEX:SPY 1H shadow alert plus deduped replay;
- zero XAU Case, research, capture and durable-output rows;
- one `CODEX_SIMULATION` Position V2 LONG with null target/expiry;
- one idempotent `CODEX_SIMULATION` close;
- no market analysis, live MCP, screenshot, provider or external output.

Both commands created their databases only under the operating-system temporary
directory. They do not authorise or imply production migration.

## Verification

```text
Focused cross-module regression: 190 passed
Complete repository regression: 962 passed, 1 skipped in 140.34s
Both skill quick validations: PASS
Python compileall: PASS
git diff --check: PASS
Secret-pattern review of new artifacts: no runtime credential found
```

## Truth ceiling and next live evidence

The active XAU intraday path remains compatibility authority. No production
process, database, TradingView layout/alert, credential, provider, output,
broker or order surface was changed by this source release. A natural post-LIQ
Renko V3 E1 is still required for natural-market acceptance. The disabled SPY
profile is not live multi-symbol/Swing readiness; live certification requires a
dedicated profile-bound capture target, exact MCP/screenshot identity evidence,
and a separately approved activation record.
