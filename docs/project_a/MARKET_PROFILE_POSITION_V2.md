# Market Profile + Position V2 foundation

`project_a.market_profiles` is a strict, canonical-SHA profile contract pinned
to `project_a.market_profile/1`. Its
only timeframe vocabulary is `W,D,4H,1H,15m,5m,1m,5s`. A profile declares its
required, optional, context and entry timeframes; entry timeframes must be
required. `INTRADAY_COMPAT_V1` is the legacy XAU compatibility policy
(`FIXED_1R_24H`) and is not routed into Position V2.

Position V2 is additive and uses separate `project_a_position_v2_*` tables.
Its Swing/Position candidates require `target_price IS NULL` and
`expiry_time IS NULL`. Close evidence is append-only and accepts only `STOP`,
`JONES`, `CODEX_SIMULATION`, or `INVALIDATION`, with actor, provenance and an
idempotency key. A `CODEX_SIMULATION` candidate is forbidden from a Jones close.

Included profiles are enabled XAUUSD/ICMARKETS intraday compatibility and
disabled `AMEX:SPY` shadow Swing certification. Disabled means no production
ingress, capture, provider, order, or output activation is implied.

The `enabled` declaration is deliberately excluded from the profile identity
hash and the immutable profile ledger. It is certification metadata, never a
live runtime switch; enabling a profile requires a separately approved runtime
composition rather than mutating this foundation.
