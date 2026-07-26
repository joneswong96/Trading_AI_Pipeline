# Project: trading-auto — active Project A authority

## Current product

Project A is a **read-only, durable XAUUSD Case flow and Case Console**. It is
not Operating and has no provider, Telegram, Notion, MT5, broker, writer, or
order authority.

- The only Case creator is a valid confirmed `LIQ_V2` revision `9`
  `LIQ_TOUCH` for `ICMARKETS:XAUUSD` 5m.
- Only a post-LIQ `RENKO_E1` queues incremental review. Other Renko events are
  durable context only.
- Immutable LIQ canonical-event and Case facts are the only numeric level
  authority. `Liquidity Levels V2` on TradingView is exact-study presence and
  screenshot confirmation only; never extract numeric plot values from it.
- `HPA`, `SNR_HPA`, and an independent SNR level model are forbidden on the
  active Case path. The capture-plan validator fails closed if reintroduced.

Read [docs/project_a/CURRENT_AUTHORITY.md](docs/project_a/CURRENT_AUTHORITY.md)
before changing Project A code, plans, configuration, runtime instructions, or
tests. The Case contract and current capture plan are the implementation
authorities.

## M0 quarantine

The pre-Project-A M0 screenshot/vision/alert system is **QUARANTINED / PARKED,
NON-AUTHORITATIVE, and not part of active Project A**. Its source is preserved
for future reconsideration, but it must not start, emit output, or supply
instructions/configuration to Project A. `ingest.webhook_server` is the parked
M0 port-8000 entrypoint; it requires an explicit future reactivation
acknowledgement and is never an active Project A startup command.

Do not treat `analyze/`, `scheduler/`, legacy `ingest/parser.py`,
`ingest/trigger.py`, `config/assets.yaml`, `docs/SPEC.md`, or legacy Session
2–5 documents as Project A authority.

## Safety invariants

- XAUUSD only; `SHADOW`; `MT5_DEMO`; no live execution or order placement.
- Capture service: loopback `127.0.0.1:8765`; approved production CDP: 9333.
  Port 9222 is supplemental-only if a future plan expressly selects it. Port
  4999 is test/acceptance only.
- Default Case DB: `storage/project_a_case.db`; it must carry the managed
  `project_a_case_*` schema. `storage/project_a.db` is historical pre-Case,
  read-only evidence: never initialize, migrate, or write Case data to it.
  Never modify a live DB for diagnosis.
- No claim of Integrated, Validated, Operating, or `VERTICAL_SLICE_PROVEN`
  without fresh runtime evidence.
- Run no provider, output, broker, notification, TradingView mutation, or
  canary unless separately authorised.

## Verification

Use Python 3.11. Run focused Project A tests before the full suite:

```powershell
py -3.11 -m pytest tests/test_project_a_m0_quarantine_authority.py -q
py -3.11 -m pytest tests/ -q
```
