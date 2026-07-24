# Case core migration V1

`project_a_analysis.case_schema.ensure_case_schema` adds the Case core with its
own V1 checksum ledger, atomically and idempotently. It creates Cases, immutable
baseline and capture bindings, LIQ event history, Story mapping, state history,
and audit records without rewriting existing Story/Event/Job rows.

The migration runs only when a Project A store is opened. It is additive: a
repeated startup verifies the ledger checksum and performs no write. A failed
migration rolls back its transaction. A database containing unmanaged legacy
`project_a_case_*` tables fails closed before Case migration; no partial Case
objects are committed.

Rollback for this intermediate branch is code/config rollback before activation;
there is no deployment authority. Do not delete Case tables or mutate immutable
baseline facts. Renko projection is explicitly blocked with
`CASE_PROJECTION_NOT_IMPLEMENTED` until Prompt 4.
