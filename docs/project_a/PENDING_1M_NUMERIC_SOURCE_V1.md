# PENDING_DEDICATED_1M_NUMERIC_SOURCE (V1)

Status: **APPROVED FUTURE REQUIREMENT — NOT YET MATERIALISED**

## Why this exists

Confirmed closed-bar **MACD 1m** and deterministic **EXP 1m** context are
approved E1 delta evidence requirements. They cannot be supplied under the
current approved production authority:

- The approved `xau_intraday` layout (`9333/cpPWuLlN`) keeps the **1m pane as
  `volume_candles`** for visual context; the 5m pane is `standard_candles` and is
  the numeric authority.
- The read-only capture architecture never derives numeric authority from a
  `volume_candles` pane. This is enforced independently at three layers:
  - `project_a_capture_service/capture.py` `_fields_for` (refuses numeric
    extraction from any non-`standard_candles` pane);
  - `project_a_capture_service/cdp.py` `validate_view` (`CHART_TYPE_MISMATCH`);
  - `tests/test_project_a_evidence_bundle_v1.py::test_volume_panes_are_visual_context_only`.
- The approved layout has no XAUUSD 1m `standard_candles` pane, so no compliant
  1m numeric read exists today.

The Prompt 4 attempt to obtain these reads by redefining the production 1m pane
as `standard_candles` corrupted the approved mixed-chart authority and was
reverted (Prompt 4-R2A). `read_9333_xau_macd_1m` and
`read_9333_xau_expansion_context_1m` were removed from baseline and E1 plans.

## Required final source (must all hold before materialisation)

- a **separate, dedicated** TradingView layout (not the existing production
  mixed layout, which stays protected and unchanged);
- port `9333`;
- account `Jonesy_Wong`;
- `ICMARKETS:XAUUSD`;
- `1m`;
- `standard_candles`;
- standard MACD on close, EMA `12/26/9`;
- deterministic EXP context derived from confirmed 1m OHLC;
- structured-read only;
- no Project A alert on this layout;
- no navigation and no runtime chart mutation;
- no silent fallback;
- exact layout ID, target ID, source hash, and materialisation evidence are
  **pending controlled human materialisation and verification** — not invented
  here.

## What is not permitted

- Do not invent a layout ID, target ID, or source hash.
- Do not weaken the volume-pane visual-context-only guard or chart-identity
  validation.
- Do not mutate the existing production layout to obtain these reads.

When the dedicated 1m `standard_candles` source is materialised and verified,
re-introduce `read_9333_xau_macd_1m` and `read_9333_xau_expansion_context_1m`
bound to that new source, recompute frozen plan hashes, and update
[CASE_CONTRACT_V1](CASE_CONTRACT_V1.md).
