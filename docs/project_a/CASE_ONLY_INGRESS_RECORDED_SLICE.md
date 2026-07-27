# Case-only ingress: recorded vertical slice

`project_a_ingress.create_case_ingress()` is the only Case-only HTTP
composition root. It is **inactive by default**: importing it creates no
database, reads no environment configuration, starts no listener, and every
receipt request receives `CASE_INGRESS_DISABLED`.

An enabled instance is deliberately test-only. The caller must supply both an
in-memory bearer value and an explicit OS-temporary database path. It refuses
`storage/project_a_case.db` before constructing the producer adapter. It never
binds a port; a future runtime activation requires a separate Jones decision.

For an authenticated received body, the route accepts only the existing raw
producer authority and calls the existing `ProjectARawProducerAdapter` and Case
composition root. Authentication is checked before body receipt persistence.
Renko events additionally require a positive integer sequence and a matching
stage. The route neither invokes capture nor provider/output paths.

The recorded fixture slice proves, against an isolated temporary database:

1. a valid `LIQ_V2/9 LIQ_TOUCH` creates one Case and one plan-1.5 baseline
   capture request;
2. the recorded Baseline outcome validates as `B / E1_REQUIRED / WAIT`;
3. a later `RENKO_E1` creates one bounded E1 delta on the same Story, whose
   recorded outcome has `NO_MATERIAL_CHANGE` and remains auditable;
4. replayed LIQ/E1 receipts are idempotent; pre-LIQ E1 creates no Case;
5. wrong authentication, producer, symbol, schema, or Renko sequence fails
   closed.

The slice performs no live capture request, provider invocation, outbox write,
or external output. It is not a natural plan-1.5 Case and does not activate a
runtime listener.
