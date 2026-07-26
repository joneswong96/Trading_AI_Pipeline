"""Current Project A authority guards."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml


_RETIRED_FIB = "h" + "pa"
_RETIRED_COMBINED_LEVEL_READ = "snr" + "_hpa"
FORBIDDEN_LEGACY_LEVEL_MARKERS = (
    _RETIRED_FIB,
    _RETIRED_COMBINED_LEVEL_READ,
    "independent_snr",
    "independent snr",
)


def _walk(value: Any) -> list[str]:
    if isinstance(value, Mapping):
        return [str(key) for key in value] + [item for child in value.values() for item in _walk(child)]
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [item for child in value for item in _walk(child)]
    return [str(value)]


def assert_no_legacy_level_dependency(value: Any, *, surface: str) -> None:
    """Reject retired parallel level authority on an active surface."""
    normalized = "\n".join(_walk(value)).lower()
    offenders = [marker for marker in FORBIDDEN_LEGACY_LEVEL_MARKERS if marker in normalized]
    if offenders:
        raise RuntimeError(
            f"active Project A {surface} reintroduced retired level authority: {', '.join(offenders)}"
        )


def assert_capture_reads_are_liq_v2_only(reads: Sequence[Mapping[str, Any]]) -> None:
    """Ensure the active plan has one Liquidity Levels V2 authority, not a second vote."""
    assert_no_legacy_level_dependency(reads, surface="capture plan")
    for read in reads:
        request_id = str(read.get("request_id", "")).lower()
        read_kind = str(read.get("read_kind", "")).lower()
        if "snr" in request_id or "snr" in read_kind:
            raise RuntimeError("active Project A capture plan cannot contain an independent SNR read")


def load_current_authority_configuration(path: str | Path) -> dict[str, Any]:
    """Load the active configuration and reject a retired level dependency."""
    loaded = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise RuntimeError("active Project A configuration must be a mapping")
    assert_no_legacy_level_dependency(loaded, surface="configuration")
    return loaded
