# Case Console (read-only) + Operational Health (V1)

Status: **read-only tooling**. Does not start services, mutate Cases, close
Stories, call providers, or write outputs. Not a web listener.

Run under the pinned interpreter:

```bash
uv run --python 3.11 --with-requirements requirements.txt python -m project_a_analysis.console --db "$PROJECT_A_DB" <command>
```

`--format json` (default, machine) or `--format text` (operator). Output is
deterministic for a fixed clock and redacts any secret-like field.

For future live Case inspection, set `PROJECT_A_DB` only to
`storage/project_a_case.db`. The historical `storage/project_a.db` is rejected
before Console startup. Explicit OS-temporary DB paths are allowed only for
isolated tests.

## Commands

- `health` — Python runtime policy, DB schema status, worker heartbeats + age,
  provider enabled/disabled (approval-gated, disabled by default), writer /
  broker / order flags (sealed disabled), optional future 1m capability state, quarantine
  counters, job counts, and audit-chain validity, each classified and rolled up
  to an overall status.
- `cases` — open Cases: `case_id`/`story_id`, level identity/version, LIQ source
  time, touch count, Case version, `e1_count`, latest Opportunity Grade / Entry
  Decision, evidence completeness, last update.
- `case --case-id <id>` — immutable baseline, LIQ/retouch history, Renko
  observation/projection timeline, E1 chain, latest Story State, missing
  evidence/capability gate, and Jones decision status. Invalid id fails closed
  (exit 3).
- `quarantine` — counters + pending/orphaned/projected observations with source/
  receipt time, grace deadline, disposition, and eligible Case references.
- `jobs [--status --stage --case-id]` — jobs with capture/provider attempts and
  status/retry history.
- `audit` — append-only chain validity and the first invalid record index.

## Health classification

`HEALTHY` / `DEGRADED` / `BLOCKED` / `UNKNOWN`, rolled up as the worst component.

- Missing optional future 1m numeric context is reported as metadata and does
  not degrade the current Case path. Genuinely required missing evidence still
  produces **DEGRADED**.
- Stale worker heartbeat (> 120 s) ⇒ **BLOCKED**; no heartbeat yet ⇒ **UNKNOWN**.
- Provider disabled by policy ⇒ expected (HEALTHY, not an error).
- Broker / order / writer disabled ⇒ expected and required (HEALTHY).
- Technical failures and sweep failures remain **visible** until resolved by a
  future approved mechanism — "no fail disappeared."

## Jones closure (displayed, never invoked here)

Only `project_a_analysis.cli decision --story-id <id> --value ENTERED|SKIPPED`
(actor JONES) closes a Story/Case. Elapsed time, quarantine orphaning, degraded
evidence, technical failure, and `E2`/`MAIN`/`FIRE`/`RESET` can never close a
Case. The Console only shows this status.
