# Capability Contract Migration 1.1

Status: **CURRENT ACTIVE MIGRATION**

## Decision

The dedicated XAUUSD 1m standard-candle numeric source is not a current
mandatory Product requirement. The current Baseline/E1 contract labels bounded
1m MACD and Expansion context optional/future, and the active capture plans do
not request those reads.

## Authority trace

- `045f749` records the current Product contract and labels 1m context
  optional/future.
- `6fb1268` restored the approved mixed layout and removed unsupported 1m reads
  after the Prompt 4 chart-type correction was reverted.
- `f025a2c` added the degraded-evidence gate that treated those absent future
  reads as a mandatory cap. That was an operational hardening choice, not a
  current Case-creation or decision authority.

## Active-consumer audit

- LIQ admission uses immutable `LIQ_V2` event facts only.
- Baseline capture uses the fixed plan 1.5 reads and approved screenshots.
- E1 capture uses current XAU price/closed OHLC, 5m MACD, Renko, and price
  action; its read set contains no 1m numeric request.
- The provider is disabled, but its result materializer now gates only
  capabilities declared required by this versioned module.
- The Console reports optional 1m evidence debt without classifying the Case as
  degraded or inventing numeric values.

## Migration

`project_a.evidence_capability/1.1` changes the active required capability map
to empty and retains the 1m reads as explicit optional/future metadata. The
volume-candle visual-context-only guard, source identity checks, freshness
checks, immutable LIQ authority, plan hashes, and historical R4 evidence are
unchanged.
