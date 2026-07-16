# Project A Event V1 compatibility matrix

Status: **Reader-first foundation; all V1 writers disabled**

Implementation baseline: `6c23b2ee40faeee38f901893e39fa743f7eff5f4`

## Reader and writer status

| Contract | Reader | Writer/runtime endpoint | Trusted receipt | State/dispatch authority |
|---|---|---|---|---|
| Frozen `EVENT_SCHEMA_V0_2` | Enabled, unchanged | Existing frozen profile only; no change here | Producer field retained as `legacy_declared_received_at`; trusted only from separate proven receipt metadata | Only supported combinations below |
| `PROJECT_A_WIRE_EVENT_V1` | Enabled for validation/recorded replay | **Disabled / not implemented** | Forbidden | None; producer evidence only |
| `PROJECT_A_CANONICAL_EVENT_V1` | Enabled for validation/recorded replay | **Disabled / not connected to Session 2** | Required, trusted Python ingress field | Recorded foundation result only; no runtime consumer enabled |
| Unknown/ambiguous family or version | Rejected | Disabled | None | None |

No config selects a V1 writer. `config/project_a.yaml` remains pinned to
`EVENT_SCHEMA_V0_2`, SHADOW, MT5_DEMO, `live_execution=false`, and
`order_placement=false`.

## Deterministic rules

- Reader selection uses the explicit `(contract_family, schema_version)` pair.
  Event 0.2 is the sole exception because its frozen shape predates
  `contract_family`; it is recognized only as `schema_version=0.2` with no family.
- Wire V1 is validated before Canonical V1 construction. Canonical V1 embeds the
  original wire object and recomputes content hash, semantic hash, canonical ID,
  setup ID, correlation, causation, and execution-profile binding.
- `canonical_content_hash` is SHA-256 over canonical UTF-8 Wire V1 bytes.
  `raw_content_hash` is SHA-256 over exact received bytes.
- Exact receipt dedupe keys `(transport_identity, canonical_content_hash)`.
  Semantic dedupe uses only `project-a-evidence/1.0`; source/transport metadata,
  checksums, extensions, receipt/emission times, IDs, optional 5s data, and spread
  do not participate.
- Stable `setup_id` is a trusted Python hash over symbol, authoritative AOI/SNR
  identities, hypothesis, and setup origin. Producer event ID, timestamps,
  transport, machine identity, and randomness do not participate.
- Canonical JSON is UTF-8, sorted-key, compact JSON with preserved array order,
  lowercase booleans/null, unescaped Unicode, and finite deterministic numbers.

## Lifecycle compatibility

| V0.2 event | Read | State mutation | Dispatch | Result |
|---|---:|---:|---:|---|
| `SETUP_INVALIDATED` + `STRUCTURAL_BREAK` | Yes | Yes | No | `LEGACY_V02_VALIDATED` |
| `SETUP_EXPIRED` + `EXPIRED` | Yes | Yes | No | `LEGACY_V02_VALIDATED` |
| `ENTRY_WINDOW_OPEN` | Retain raw | No | No | `UNSUPPORTED_LIFECYCLE_V02` |
| `ENTRY_WINDOW_CLOSED` | Retain raw | No | No | `UNSUPPORTED_LIFECYCLE_V02` |
| `THESIS_INVALIDATED` | Retain raw | No | No | `UNSUPPORTED_LIFECYCLE_V02` |

Wire/Canonical V1 can represent explicit entry-window and thesis invalidation
evidence, but no Session 1 writer may emit it and no runtime consumer is enabled.

## Migration and replay

1. Never mutate or relabel Event 0.2. Frozen schema/fixture byte hashes are pinned
   in the migration fixture and tests.
2. A V0.2 record without separate trustworthy receipt provenance remains
   `LEGACY_UNVERIFIED`; its producer `received_at` is not promoted.
3. A separately recorded receipt may be attached only with exact
   `LEGACY_TRUSTED` provenance and strict receipt identity/timestamp validation.
4. Wire-to-Canonical V1 conversion requires exact raw UTF-8 JSON bytes and an
   actual trusted receipt clock. Historical receipt time is never fabricated.
5. Replay may use an explicit replay clock, but it remains audit metadata and
   cannot become historical `received_at`.
6. Migration fixtures are non-production, make no state change, and exercise
   legacy read, trusted/unverified receipt, canonicalization, exact duplicate,
   metadata-only semantic duplicate, genuine evidence change, and unsupported
   legacy lifecycle retention.

## Fail-closed rules

Unknown/ambiguous versions, malformed/non-UTF-8/duplicate-key raw JSON, raw/object
mismatch, producer-supplied receipt/canonical fields, unsafe profile, provisional
HTF Analysis Ready evidence, invalid geometry, non-finite values, oversized
extensions, canonical hash/ID tampering, and unsupported V0.2 lifecycle mutation
all fail before dispatch.

## Candidate remediation

- Session 1: rebuild against Wire V1 only after trading semantics/source/HTF
  ratification.
- Session 2: patch/revise to host these readers and trusted canonicalization.
- Session 3: patch canonical input binding and regenerate fixtures.
- Session 4: patch cached-release/request attestation.
- Session 5: patch canonical handoff, identity, and persistence binding.

Approval of this reader foundation does not approve any candidate or writer.
