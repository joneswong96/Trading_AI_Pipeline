# Screenshot evidence fixtures

These examples contain no live layout, target, account, or image bytes.

## Valid visual context

```json
{"profile":{"symbol":"PROFILE_SYMBOL","feed":"PROFILE_FEED","timeframe":"PROFILE_TIMEFRAME"},"receipt":{"artifact_sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","captured_at":"2026-01-01T00:00:02Z"},"pre_render_attestation":{"target_id":"target-x","at":"2026-01-01T00:00:01Z","bound":true},"post_render_attestation":{"target_id":"target-x","at":"2026-01-01T00:00:03Z","bound":true},"visible":{"symbol":"PROFILE_SYMBOL","feed":"PROFILE_FEED","timeframe":"PROFILE_TIMEFRAME","target_binding_verified":true}}
```

Expected: `ATTESTED` only after both render attestations bind the same frame/target and the supplied freshness window passes. A receipt timestamp alone yields `UNVERIFIED`. Record visual facts separately from numeric MCP facts.

## Stale or mismatched image

```json
{"receipt":{"artifact_sha256":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb","captured_at":"2025-01-01T00:00:00Z"},"pre_render_attestation":null,"post_render_attestation":null,"visible":{"symbol":"OTHER_SYMBOL","feed":"OTHER_FEED","timeframe":"OTHER_TIMEFRAME","target_binding_verified":false}}
```

Expected: `UNVERIFIED` without both attestations; return `STALE` when complete attestations are outside the supplied window and `MISMATCH` for identity disagreement. If the artifact is unreadable, lacks a receipt/hash, or has contradictory claimed identity, return `INVALID`.

## Numeric boundary

If a displayed number differs from an MCP field, report the visual discrepancy as `MISMATCH`; keep the MCP/canonical value authoritative and never substitute the screenshot number.
