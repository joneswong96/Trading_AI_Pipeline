# Owner decisions — 2026-08-03

Status: **APPROVED FOR SHADOW IMPLEMENTATION AND SIMULATION**.

These decisions extend Project A without authorising broker connectivity, order
placement, or an unlabelled provider result. Existing XAUUSD evidence remains
immutable and keeps its historical semantics.

- Sol owns product architecture, contracts, review, and acceptance. Terra may
  implement bounded tasks which Sol independently reviews.
- TradingView owns market selection, watchlists, alert generation, and any
  upstream ranking. Project A receives only profile-allowlisted alerts and does
  not become a broker or autonomous market scanner.
- TradingView MCP numeric evidence and screenshot visual evidence are separate
  skills and separate evidence classes. Screenshots never replace canonical or
  MCP numeric facts. A capture timestamp alone never proves visual freshness.
- The supported timeframe vocabulary is `W`, `D`, `4H`, `1H`, `15m`, `5m`,
  `1m`, and `5s`. A profile declares which are required, optional, contextual,
  triggering, and entry timeframes; no Case silently requires all eight.
- Existing XAUUSD intraday behaviour remains compatibility authority until a
  separately versioned profile is certified. Multi-symbol identity is
  profile-pinned by profile ID/version, symbol, feed, producer, and timeframe.
- A natural post-LIQ Renko V3 E1 is required for live acceptance. Before one
  occurs, an authenticated OS-temporary `MANUAL_CODEX_SIMULATION` must prove the
  same intake, projection, E1 count, job, and replay boundaries without writing
  to the production database.
- `MANUAL_CODEX_SIMULATION` is not `SOL_PROVIDER_RESULT`, cannot impersonate
  Jones, cannot place orders, and cannot be presented as natural-market or live
  provider evidence.
- Swing and Position profiles do not require a target price or a fixed 24-hour
  expiry. They may remain open until a profile-defined stop, explicit Jones
  close, explicitly labelled Codex simulation close, or ratified invalidation.
  Existing intraday 1R/24-hour historical candidates are not reinterpreted.
- Multi-symbol alert rate is expected to remain low. The current ingress limit
  remains a safety control, must be configurable and observable, and is not a
  blocker for the first shadow profile.
- A single AI-PC bootstrap and operations runbook must cover source, pinned
  dependencies, Chrome/CDP, TradingView layouts and alerts, credentials,
  tunnel, ingress, MCP capture, screenshots, workers, simulation, health,
  recovery, and acceptance from a clean machine.
- Initial certification is shadow-only: one XAUUSD intraday path and one
  disabled-by-default non-XAU ETF Swing profile. No new profile is live merely
  because its schema or simulation passes.
