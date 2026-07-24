# Case core migration V1

`project_a_analysis.case_schema.ensure_case_schema` adds the Case core with its
own V1 checksum ledger, atomically and idempotently. It creates Cases, immutable
baseline and capture bindings, LIQ event history, Story mapping, state history,
Renko observation/projection ledgers, and audit records without rewriting
existing Story/Event/Job rows.

The migration runs only when a Project A store is opened. It is additive: a
repeated startup verifies the ledger checksum and performs no write. A failed
migration rolls back its transaction. A database containing unmanaged legacy
`project_a_case_*` tables fails closed before Case migration; no partial Case
objects are committed.

The unreleased V1 schema was safely revised before deployment to remove the
misleading `expires_at`, permit the same Renko source event in independent Case
jobs, and add append-only Renko tables. Fresh migration plus repeated startup
is the executable idempotency path. A database carrying a previous unreleased
checksum fails closed and must be recreated before activation; no deployed
migration is implied. Reorder recovery is idempotent and records either
`PROJECTED` or `ORPHAN_NO_PRIOR_LIQ` after its 10-second grace.

Rollback for this intermediate branch is code/config rollback before activation;
there is no deployment authority. Do not delete Case tables or mutate immutable
baseline facts.
