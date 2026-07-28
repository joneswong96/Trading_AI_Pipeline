# Project A canonical V3 producer contract

This is a repo-only authority map. It does not alter the ingress validator or
create a Pine source artifact. The accepted non-secret reference is
`fixtures/project_a/section2_producer_events_v1.json`.

## Exact constants and lifecycle

| Field | Authority | Required value / rule |
|---|---|---|
| `schema` | Authorized immutable contract constant | `project_a.liquidity_event/1.0` |
| `producer_id` | Authorized immutable contract constant | `LIQ_V2` |
| `producer_revision` | Authorized immutable contract constant | `9` |
| `event` | Pine-authoritative, contract-enumerated | `LIQ_TOUCH` for the natural Case trigger; other valid values are `LIQ_APPROACH`, `LIQ_REJECT`, `LIQ_BREAK`, `LIQ_INVALIDATED` |
| `lifecycle` | Deterministic Pine mapping | `LIQ_TOUCH` → `HIT`; approach/reject/break/invalidation map to the committed lifecycle enum |
| `symbol` | Authorized immutable product constant | `XAUUSD` |
| `feed` | Authorized immutable product constant | `ICMARKETS` |
| `anchor_timeframe` | Authorized immutable product constant | `5m` (the validator also accepts the source alias `5`) |
| `confirmed` | Authorized immutable contract constant for Case admission | JSON boolean `true`; must represent the producer's confirmed bar state |

## Pine-authoritative fields

Pine must truthfully emit `event_id`, `source_bar_time`, `side` (`ASK` or
`BID`), `source_creation_identity`, `created_at_source`, `level_version`,
`level_price`, `market_price`, `tick_size`, `grade` (`PRIME`, `VALID`, or
`WEAK`), `mtf_confluence` (non-negative integer), `touch_count` (non-negative
integer; at least 1 for Case admission), and `freshness_status` plus the
level/market freshness fields when supplied.

`source_creation_identity` must be a non-empty producer-native string or
object. The accepted reference uses source family, pivot time, sequence, and
source timeframe. `event_id` is part of the dedupe key
`producer_id + producer_revision + event_id`; Pine must keep it deterministic
for duplicate delivery of the same semantic event.

`source_bar_time`, `created_at_source`, and optional `emitted_at` must be UTC
RFC 3339 values ending in `Z` (or the validator's explicitly supported epoch
milliseconds representation). Decimal values must be JSON decimal strings or
JSON integers, never binary-float values.

Optional ATR evidence is `confirmed_5m_atr14`, `atr_confirmed`, and
`atr_freshness_status`; when the ATR value is present, the companion fields
are required and validated.

## Unavailable from the lightweight payload

The fields `schema`, `producer_id`, revision, product identity, confirmation,
source identity, source and creation timestamps, level/market separation,
tick size, grade, lifecycle, level version, and freshness cannot be recovered
from only `engine,event,side,tf,price,mtf,touches`. They must come from Pine
authority or an explicitly approved versioned contract amendment. The server
must not infer them from receive time or synthesize them.

## Auth and persistence boundary

`__project_a_auth` is an ingress envelope field only. Authentication must
complete before stripping it; the stripped canonical JSON is what reaches the
producer detector/parser and any eventual persistence/hash path. TEST or
noncanonical objects are validation-only and must not consume the natural
campaign slot.
