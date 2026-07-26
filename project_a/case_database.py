"""Authority boundary for the active Project A Case V1 database."""
from __future__ import annotations

import tempfile
from pathlib import Path

from capture.base import ROOT


ACTIVE_CASE_DATABASE = (ROOT / "storage" / "project_a_case.db").resolve()
HISTORICAL_PRE_CASE_DATABASE = (ROOT / "storage" / "project_a.db").resolve()
_TEMPORARY_ROOT = Path(tempfile.gettempdir()).resolve()


class CaseDatabaseAuthorityError(ValueError):
    """Raised before a non-authoritative database can be opened by Case code."""


def _resolved(path: str | Path) -> Path:
    return Path(path).expanduser().resolve(strict=False)


def _is_temporary(path: Path) -> bool:
    try:
        path.relative_to(_TEMPORARY_ROOT)
    except ValueError:
        return False
    return True


def require_case_database(path: str | Path, *, surface: str) -> Path:
    """Return an authorised Case DB path or fail before any database operation.

    Production authority is deliberately exact: only ``project_a_case.db`` is
    accepted. Explicit paths below the OS temporary directory remain available
    for isolated tests and never become a production fallback.
    """
    candidate = _resolved(path)
    if candidate == HISTORICAL_PRE_CASE_DATABASE:
        raise CaseDatabaseAuthorityError(
            f"{surface} refuses historical pre-Case evidence DB "
            f"{HISTORICAL_PRE_CASE_DATABASE}; use {ACTIVE_CASE_DATABASE} or an explicit temporary DB"
        )
    if candidate == ACTIVE_CASE_DATABASE or _is_temporary(candidate):
        return candidate
    raise CaseDatabaseAuthorityError(
        f"{surface} refuses non-authoritative DB {candidate}; production must use "
        f"{ACTIVE_CASE_DATABASE}, while isolated tests must use an explicit path under {_TEMPORARY_ROOT}"
    )
