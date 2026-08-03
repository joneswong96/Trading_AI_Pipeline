# Profile-aware alert identity V2 (disabled shadow)

`ingest.project_a.shadow_alert_identity_v2` is an additive, temporary-only
ledger for the declared disabled `spy_amex_shadow_swing_v1` profile. It does
not alter the XAU raw-producer, numeric-state, Case, capture, analysis, output,
or runtime contracts.

The adapter first uses the existing strict `parse_numeric_event` parser. A
shadow record is accepted only when all of these match exactly:

- `LIQ_V2` revision `9`, `LIQ_TOUCH`, confirmed;
- `symbol=SPY`, `feed=AMEX`, `anchor_timeframe=1H`;
- `market_profile_id=spy_amex_shadow_swing_v1`; and
- `market_profile_sha256` equals the current canonical SHA-256 of the
  allowlisted `project_a.market_profiles` profile.

The ledger accepts only a database under the OS temporary directory. Its rows
are immutable and pin the profile ID/version plus producer identity. Every row
has `DISABLED_SHADOW` disposition and hard-coded zero Case, research, provider,
writer, and order eligibility. A retry with the same profile-aware producer
identity and semantic payload is idempotent; different semantics fail closed.

No production database or runtime composition invokes this contract. The
existing XAUUSD/ICMARKETS/5m path remains the sole active Case creator and
retains its original source-authority checks.
