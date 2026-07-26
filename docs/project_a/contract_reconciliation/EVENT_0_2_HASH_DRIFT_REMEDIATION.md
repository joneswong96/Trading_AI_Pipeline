> **HISTORICAL / NON-AUTHORITATIVE / NOT FOR CURRENT PROJECT A.** This artifact documents the retired M0 or Session 0–5 architecture. It is retained for Git-history inspection only and must not define active Project A instructions, configuration, startup, schemas, prompts, runtime, notifications, or outputs. Current authority: `docs/project_a/CURRENT_AUTHORITY.md`.
# Event 0.2 frozen-hash drift remediation

## Classification

**A — committed contract/schema/fixture changes were intentional and the test
constants were stale.**

## Evidence and selected authority

`d10f6eaf44658caa83dba19009eeef5162cf033c` introduced both authoritative files:

- `fixtures/project_a/event_cases.json` — SHA-256
  `73468e68a2417ac7566457b1b3e4d92e9f34a38dc59b82bb577b423ce1eb8c58`;
- `contracts/schemas/event_schema_v0_2.json` — SHA-256
  `7aa3d862b386ff4db3f23d3af8f9c18ed99e6e70db785a0036eb56ec42534028`.

Both files are byte-identical between that commit and baseline
`7ceca6dd4235fb9306f57c23ec845d595a3fab84`. `c0bea3b726a1f83c1c42c8a5c992fb1128b04db9`
later introduced the incompatible constants in `tests/test_project_a_event_v1.py`
and `fixtures/project_a/event_v1_migration_cases.json`.

The selected authority is the unchanged `d10f6eaf` schema/fixture pair, its
registered validator, and replay consumers. The schema validates as Draft 2020-12;
all five fixture cases marked valid validate; replay consumes the same pair.

Restoring content to the stale constants is rejected: no commit ever changed
either frozen artifact after `d10f6eaf`, and it would replace a validated,
replay-consumed authority with bytes unsupported by repository history. The
minimal coherent correction updates every pinned hash reference to the existing
authority rather than changing contract content.
