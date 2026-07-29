"""Machine-enforced Python runtime floor for Project A entry points.

Prose runbooks previously pinned Python 3.11. Python 3.10's
``datetime.fromisoformat`` rejects otherwise-valid RFC 3339 timestamps with
one or two fractional-second digits, which would silently reject valid producer
events at the wire boundary. Every Project A runtime entry point must therefore
call :func:`enforce_python_floor` *before* opening a database, binding a socket,
or doing any other side-effecting work, so an unsupported interpreter fails
immediately with a deterministic, actionable diagnostic instead of corrupting
data or emitting confusing downstream errors.

The policy is intentionally exact — only CPython 3.11.x is an evidence-supported
runtime (the committed test suite is green on 3.11 and the runbooks pin
``uv run --python 3.11``). No positive evidence exists for 3.12+, so the ceiling
is closed rather than guessed open. Widen ``MAX_PYTHON_EXCLUSIVE`` only with test
evidence on the new minor version.
"""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Sequence


_ROOT = Path(__file__).resolve().parents[1]


# (major, minor) policy bounds. Inclusive floor, exclusive ceiling.
MIN_PYTHON: tuple[int, int] = (3, 11)
MAX_PYTHON_EXCLUSIVE: tuple[int, int] = (3, 12)
PYTHON_POLICY = ">=3.11,<3.12"


class UnsupportedPythonRuntime(RuntimeError):
    """Raised when a Project A entry point runs on an unsupported interpreter."""


def _version_tuple(version_info: Sequence[int] | None) -> tuple[int, int, int]:
    import sys

    raw = tuple(version_info) if version_info is not None else tuple(sys.version_info)
    parts = [int(part) for part in raw[:3]]
    while len(parts) < 3:
        parts.append(0)
    return (parts[0], parts[1], parts[2])


def python_runtime_status(version_info: Sequence[int] | None = None) -> dict[str, object]:
    """Return a deterministic, secret-free runtime-compatibility report."""
    version = _version_tuple(version_info)
    supported = MIN_PYTHON <= (version[0], version[1]) < MAX_PYTHON_EXCLUSIVE
    return {
        "python_version": ".".join(str(part) for part in version),
        "policy": PYTHON_POLICY,
        "supported": supported,
        "min_python": ".".join(str(part) for part in MIN_PYTHON),
        "max_python_exclusive": ".".join(str(part) for part in MAX_PYTHON_EXCLUSIVE),
    }


def enforce_python_floor(
    *, component: str, version_info: Sequence[int] | None = None
) -> dict[str, object]:
    """Fail closed unless the interpreter satisfies the supported policy.

    Call this first in every runtime entry point, before any side effect. On an
    unsupported interpreter it raises :class:`UnsupportedPythonRuntime` with an
    actionable message; on success it returns the runtime status dictionary.
    """
    status = python_runtime_status(version_info)
    if not status["supported"]:
        raise UnsupportedPythonRuntime(
            f"{component} requires Python {PYTHON_POLICY}; refusing to start under "
            f"Python {status['python_version']}. Python 3.10 and earlier reject valid "
            "RFC 3339 timestamps with one or two fractional-second digits and must not "
            "run Project A. Use `uv run --python 3.11` (see docs/project_a/"
            "PYTHON_RUNTIME_POLICY.md)."
        )
    return status


def loaded_revision(*, root: Path = _ROOT) -> str:
    """Return the checkout revision captured by a runtime at startup.

    This deliberately exposes only a full Git object ID.  It never reads
    configuration, credentials, or process environment.  ``UNKNOWN`` is
    explicit when the runtime was not started from a usable Git checkout.
    """
    try:
        completed = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=3, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "UNKNOWN"
    revision = completed.stdout.strip()
    if completed.returncode != 0 or len(revision) != 40 or any(ch not in "0123456789abcdef" for ch in revision):
        return "UNKNOWN"
    return revision
