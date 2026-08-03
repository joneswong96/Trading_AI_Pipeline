"""Strict, hash-pinned market profiles for additive Project A Position V2."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from enum import StrEnum

from contracts import canonical_json

TIMEFRAMES = ("W", "D", "4H", "1H", "15m", "5m", "1m", "5s")
PROFILE_SCHEMA_VERSION = "project_a.market_profile/1"


class ProfileMode(StrEnum):
    INTRADAY_COMPAT_V1 = "INTRADAY_COMPAT_V1"
    SWING_V1 = "SWING_V1"
    POSITION_V1 = "POSITION_V1"


class TargetExpiryPolicy(StrEnum):
    FIXED_1R_24H = "FIXED_1R_24H"
    NONE = "NONE"


def _times(values: tuple[str, ...], field: str) -> None:
    if not values or len(set(values)) != len(values) or any(value not in TIMEFRAMES for value in values):
        raise ValueError(f"{field} must be non-empty unique Project A timeframe vocabulary")


@dataclass(frozen=True)
class MarketProfile:
    profile_id: str
    symbol: str
    feed: str
    mode: ProfileMode
    required_timeframes: tuple[str, ...]
    optional_timeframes: tuple[str, ...]
    context_timeframes: tuple[str, ...]
    entry_timeframes: tuple[str, ...]
    target_expiry_policy: TargetExpiryPolicy
    enabled: bool = False

    def __post_init__(self) -> None:
        if not self.profile_id or not self.symbol or not self.feed:
            raise ValueError("profile identity is required")
        for field in ("required_timeframes", "optional_timeframes", "context_timeframes", "entry_timeframes"):
            _times(getattr(self, field), field)
        required = set(self.required_timeframes)
        if not set(self.entry_timeframes) <= required:
            raise ValueError("entry timeframes must be required")
        if required & set(self.optional_timeframes):
            raise ValueError("required and optional timeframes must not overlap")
        if self.mode is ProfileMode.INTRADAY_COMPAT_V1 and self.target_expiry_policy is not TargetExpiryPolicy.FIXED_1R_24H:
            raise ValueError("intraday compatibility profile requires FIXED_1R_24H")
        if self.mode is not ProfileMode.INTRADAY_COMPAT_V1 and self.target_expiry_policy is not TargetExpiryPolicy.NONE:
            raise ValueError("Swing/Position profiles require NONE target/expiry policy")

    def canonical(self) -> dict[str, object]:
        # ``enabled`` is intentionally absent: a profile hash pins market
        # identity/certification, not a runtime activation switch.
        return {"schema": PROFILE_SCHEMA_VERSION, "profile_id": self.profile_id, "symbol": self.symbol, "feed": self.feed,
                "mode": self.mode.value, "required_timeframes": list(self.required_timeframes),
                "optional_timeframes": list(self.optional_timeframes), "context_timeframes": list(self.context_timeframes),
                "entry_timeframes": list(self.entry_timeframes), "target_expiry_policy": self.target_expiry_policy.value}

    @property
    def canonical_sha256(self) -> str:
        return hashlib.sha256(canonical_json(self.canonical()).encode()).hexdigest()


XAUUSD_INTRADAY_COMPAT_V1 = MarketProfile(
    "xauusd_icmarkets_intraday_compat_v1", "XAUUSD", "ICMARKETS", ProfileMode.INTRADAY_COMPAT_V1,
    ("5m", "5s"), ("1m", "15m", "1H", "4H", "D", "W"), ("1m", "5m", "15m", "1H", "4H", "D", "W"),
    ("5s",), TargetExpiryPolicy.FIXED_1R_24H, enabled=True,
)
AMEX_SPY_SHADOW_SWING_V1 = MarketProfile(
    "spy_amex_shadow_swing_v1", "SPY", "AMEX", ProfileMode.SWING_V1,
    ("D", "4H", "1H"), ("15m", "5m"), ("W", "D", "4H", "1H"), ("1H",),
    TargetExpiryPolicy.NONE, enabled=False,
)

PROFILES = {profile.profile_id: profile for profile in (XAUUSD_INTRADAY_COMPAT_V1, AMEX_SPY_SHADOW_SWING_V1)}
