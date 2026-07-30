# Project A V1 dual-evidence candidate

Status: **offline candidate only**. It does not alter A-NATURAL-02, the running capture service, worker, ingress, database, or browser.

## Product authority

V1 has two parallel evidence branches, both bound to the same `case_id`, canonical LIQ event, `capture_id`, and capture-start time.

1. **9333 fixed capture** provides five approved screenshots and its existing structured reads: visual/spatial evidence plus an independent numeric observation.
2. **9222 Project A MCP** provides a complete XAU + DXY structured branch. It is not a DXY-1m supplement. Every read names one exact target; target discovery, fallback, averaging, and source impersonation are forbidden.

Overlapping fields retain both values and provenance. A disagreement is `CONFLICT`, never a silent fallback. A missing MCP value remains `UNAVAILABLE`; it may not be inferred from 9333, receive time, or another chart.

## Capability matrix

| Role / product use | 9222 exact fields | Full Baseline | E1 Incremental | State |
|---|---|---|---|---|
| XAU 1m | identity, last price, quote where exposed, OHLC, source time, confirmed, named MACD/study values | short-term structure | changed momentum | candidate |
| XAU 5m | identity, last/bid/ask/spread where exposed, OHLC, source time, confirmed, named MACD/LIQ values | primary LIQ context | LIQ→E1 comparison | candidate |
| XAU 15m / 30m | identity, price, OHLC, source time, confirmed, named studies | MTF context | changed context | candidate |
| XAU 4H / D / W | identity, price, OHLC, source time, confirmed, named studies | HTF context | retain baseline | candidate |
| DXY 15m | identity, price, OHLC, source time, confirmed, named studies | macro context | macro change | candidate |
| DXY 1m | same, only with an approved exact target | optional context | optional delta | not assumed |
| XAU 5s / Renko | identity, price, source time, confirmation, named Renko/E1 values | readiness | E1 identity/time/price/state | candidate |

`bid`, `ask`, and `spread` are recorded only when exposed by the chart API; otherwise they stay `UNAVAILABLE`. MACD and arbitrary study values also stay unavailable until a named reader proves study id, revision, series, and value-time provenance.

Full Baseline consumes the complete bound snapshot and persists its field statuses. E1 Incremental consumes a newly bound snapshot plus prior state, calculating elapsed seconds, price delta, speed and ATR magnitude without changing the LIQ facts.

## Runtime boundary

Active `capture.py` still refuses non-9333 reads. 9222 is not an active dependency, and this candidate is not deployment approval. A future owner-approved integration must provide registered exact targets and a versioned study reader, then prove conflict handling without widening the generic MCP connector.
