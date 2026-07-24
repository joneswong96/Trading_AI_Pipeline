# Python Runtime Policy (V1)

Status: **MACHINE-ENFORCED**. Not deployed; SHADOW / provider-disabled.

## Policy

Project A runs only on **CPython 3.11.x** (`>=3.11,<3.12`).

Python 3.10 and earlier reject valid RFC 3339 timestamps with one or two
fractional-second digits (`datetime.fromisoformat`), which would silently reject
valid producer events at the wire boundary. 3.11 is the only interpreter the
committed test suite is green on and the only one the runbooks pin; there is no
positive evidence for 3.12+, so the ceiling is closed rather than guessed open.

## Enforcement (three layers)

1. **Packaging metadata** — `pyproject.toml` `requires-python = ">=3.11,<3.12"`.
   `tool.uv.package = false` keeps this a virtual project, so the runbook command
   `uv run --python 3.11 --with-requirements requirements.txt python -m ...` is
   unchanged.
2. **Version selection** — `.python-version` (`3.11`) makes `uv run` auto-select
   3.11.
3. **Runtime guard** — `project_a.runtime.enforce_python_floor(...)` is called
   first in every entry point (analysis worker, analysis CLI, capture-service
   CLI, ingest webhook, Case Console) **before any DB/network/side effect**. On an
   unsupported interpreter it raises `UnsupportedPythonRuntime` with an actionable
   message and does nothing else.

## Widening the ceiling

Only after the full suite is proven green on the new minor version: bump
`MAX_PYTHON_EXCLUSIVE` in `project_a/runtime.py`, `requires-python`, and this doc
together. Do not widen speculatively.

## Not changed

The accepted RFC 3339 contract is unchanged; the failing 3.10 tests were never
"fixed" by editing tests.
