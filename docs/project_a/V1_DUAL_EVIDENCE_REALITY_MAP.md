# Project A V1 dual-evidence candidate

Status: **offline candidate only**. It does not alter A-NATURAL-02, the running capture service, worker, ingress, database, or browser.

| Evidence | Existing authority | V1 role | Gap / recommendation |
|---|---|---|---|
| Five fixed screenshots | 9333 plan-1.5 | qualitative structure and context | preserve |
| XAU 5m quote, closed OHLC, MACD, expansion, LIQ study presence | 9333 structured capture | baseline and E1 context | preserve |
| DXY 15m and Renko 5s | 9333 structured capture | macro and E1 context | preserve |
| DXY 1m exact values | compiled 9222 adapter only; current executor reports unavailable | short-horizon structured context | dedicated read-only MCP candidate, never fuzzy target selection |
| 1m / HTF numeric values on volume-candle charts | not safely extracted | not required for V1 decision until a source contract exists | neither; retain pixel evidence only |

Every source must bind the same `case_id`, canonical LIQ event, `capture_id`, capture start time, and explicit chart identity. A missing field fails closed; it may not be inferred from receive time or another chart.

The current code contains a reality contradiction: plan-1.5 has a compiled `Port9222RequestAdapter`, but `capture.py` explicitly refuses all non-9333 reads. Thus 9222 is neither an active dependency nor evidence of its unimportance; it is a deliberate V1 candidate gap.
