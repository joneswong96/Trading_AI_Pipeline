# MANUAL_CODEX_SIMULATION — isolated Renko E1 acceptance

This is a developer acceptance path only. It is labelled
`MANUAL_CODEX_SIMULATION`; it is not a TradingView alert, natural-market
evidence, a provider result, or deployment approval.

Run from the repository root:

```powershell
uv run --python 3.11 --with-requirements requirements.txt python -m project_a_simulation.e1_acceptance
```

The command has no database argument. It creates a fresh database only beneath
the OS temporary directory, uses an in-memory bearer with the existing
authenticated isolated ingress, and refuses the active `storage/project_a_case.db`.
It sends no network request, does not start a listener, does not call Sol/Terra,
does not capture screenshots, and cannot dispatch Telegram or Notion.

Expected JSON reports exactly one LIQ Case, one post-LIQ `RENKO_E1` observation,
one projection with `e1_count: 1`, one `E1_DELTA` `PENDING_CAPTURE` job, and an
idempotently deduped replay. It intentionally stops before capture or analysis.

## Canonical alert shapes

The simulation uses the current strict producer contract. A real producer
payload is not authenticated by this template; production ingress additionally
requires its current-user credential envelope. Do not add simulation labels to
a live alert.

```json
{"schema":"project_a.liquidity_event/1.0","producer_id":"LIQ_V2","producer_revision":"9","event_id":"<unique>","event":"LIQ_TOUCH","symbol":"XAUUSD","feed":"ICMARKETS","anchor_timeframe":"5m","source_bar_time":"<RFC3339-Z>","confirmed":true,"freshness_status":"FRESH","side":"ASK","source_creation_identity":{"source_family":"BODY_PIVOT","source_timeframe":"5m","source_pivot_time":"<RFC3339-Z>","source_sequence":17},"created_at_source":"<RFC3339-Z>","level_version":"1","level_price":"4050.00","market_price":"4050.50","tick_size":"0.01","grade":"PRIME","lifecycle":"HIT","mtf_confluence":4,"touch_count":1,"level_freshness_status":"FRESH","market_price_freshness_status":"FRESH","confirmed_5m_atr14":"4.00","atr_confirmed":true,"atr_freshness_status":"FRESH"}
```

```json
{"schema":"project_a.renko_event/1.0","producer_id":"RENKO_V3_SNIPER","producer_revision":"1","event_id":"<unique>","event":"RENKO_E1","symbol":"XAUUSD","feed":"ICMARKETS","timeframe":"5s","source_bar_time":"<RFC3339-Z>","confirmed":true,"freshness_status":"FRESH","stage":"E1","direction":"DOWN","signal_price":"4049.60","cycle_id":"<unique-cycle>","event_sequence":1,"e1_age_bars":0,"e2_age_bars":0,"main_age_bars":0}
```
