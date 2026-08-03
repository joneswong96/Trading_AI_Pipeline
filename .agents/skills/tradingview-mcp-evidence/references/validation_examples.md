# Numeric evidence fixtures

Use synthetic identifiers only. Replace the supplied freshness window explicitly.

## Valid read

```json
{"profile":{"symbol":"PROFILE_SYMBOL","feed":"PROFILE_FEED","timeframe":"PROFILE_TIMEFRAME","numeric_level_authority":"canonical_liq_if_declared"},"request":{"target_id":"target-x","symbol":"PROFILE_SYMBOL","feed":"PROFILE_FEED","timeframe":"PROFILE_TIMEFRAME","closed_bars_only":true},"result":{"target_binding_verified":true,"symbol":"PROFILE_SYMBOL","feed":"PROFILE_FEED","timeframe":"PROFILE_TIMEFRAME","confirmed":true,"source_time":"2026-01-01T00:00:00Z","observed_at":"2026-01-01T00:00:02Z"}}
```

Expected: `VALID` only if both timestamps meet the supplied window.

## Mismatch and conflict

```json
{"result":{"target_binding_verified":false,"symbol":"OTHER_SYMBOL","feed":"OTHER_FEED","timeframe":"OTHER_TIMEFRAME"}}
```

Expected: `MISMATCH`; list target, feed, and timeframe. For two sources reporting different values for the same defined field, return `CONFLICT`, retain both provenances, and do not select one.

## Stale or invalid

```json
{"result":{"source_time":"not-a-timestamp","observed_at":null,"confirmed":false}}
```

Expected: `INVALID` for malformed time; use `STALE` when valid times exceed the supplied window. Missing required evidence is never a valid substitute.
