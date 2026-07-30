"""Pure deterministic owner policy for the active Project A V1 Case flow.

This module is intentionally not wired to runtime materialisation.  It has no
database, provider, notification, browser, broker, or authentication surface.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import StrEnum
from collections.abc import Iterable, Sequence


CASE_GROUPING_WINDOW = timedelta(minutes=10)
HYPOTHETICAL_TRADE_EXPIRY = timedelta(hours=24)


class CaseStatus(StrEnum):
    ACTIVE = "ACTIVE"
    SUPERSEDED = "SUPERSEDED"


class Direction(StrEnum):
    LONG = "LONG"
    SHORT = "SHORT"


class TradeStatus(StrEnum):
    READY = "READY"
    WAIT_STRUCTURE = "WAIT_STRUCTURE"


class Outcome(StrEnum):
    OPEN = "OPEN"
    WIN = "WIN"
    LOSE = "LOSE"
    EXPIRED = "EXPIRED"
    AMBIGUOUS = "AMBIGUOUS"


class ReviewRoute(StrEnum):
    SOL = "SOL"
    TERRA = "TERRA"
    SOL_REVIEW = "SOL_REVIEW"


@dataclass(frozen=True)
class CaseWindow:
    level_id: str
    level_version: str
    generation: int
    first_touch_at: datetime
    status: CaseStatus = CaseStatus.ACTIVE


@dataclass(frozen=True)
class CaseTouchDecision:
    case: CaseWindow
    superseded: CaseWindow | None
    same_case: bool


@dataclass(frozen=True)
class Swing:
    price: Decimal
    confirmed_at: datetime
    kind: str
    confirmed: bool = True


@dataclass(frozen=True)
class HypotheticalTrade:
    direction: Direction
    entry: Decimal
    entry_at: datetime
    stop: Decimal | None
    target: Decimal | None
    expires_at: datetime | None
    status: TradeStatus


@dataclass(frozen=True)
class OrderedBar:
    source_at: datetime
    high: Decimal
    low: Decimal


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamps must be timezone-aware")
    return value.astimezone(timezone.utc)


def _decimal(value: Decimal) -> Decimal:
    if not isinstance(value, Decimal):
        raise TypeError("prices must be Decimal")
    return value


def group_liquidity_touch(
    previous: CaseWindow | None,
    *,
    level_id: str,
    level_version: str,
    source_at: datetime,
) -> CaseTouchDecision:
    """Apply the fixed 10x1m window; retouches never move its start time."""
    source_at = _utc(source_at)
    if previous is None:
        return CaseTouchDecision(CaseWindow(level_id, level_version, 1, source_at), None, False)
    if previous.level_id != level_id or previous.level_version != level_version:
        return CaseTouchDecision(CaseWindow(level_id, level_version, 1, source_at), None, False)
    if previous.status is not CaseStatus.ACTIVE:
        return CaseTouchDecision(CaseWindow(level_id, level_version, previous.generation + 1, source_at), None, False)
    elapsed = source_at - _utc(previous.first_touch_at)
    if elapsed < timedelta(0):
        raise ValueError("LIQ touches must not precede the Case first touch")
    if elapsed <= CASE_GROUPING_WINDOW:
        return CaseTouchDecision(previous, None, True)
    superseded = CaseWindow(
        previous.level_id, previous.level_version, previous.generation,
        _utc(previous.first_touch_at), CaseStatus.SUPERSEDED,
    )
    successor = CaseWindow(level_id, level_version, previous.generation + 1, source_at)
    return CaseTouchDecision(successor, superseded, False)


def create_hypothetical_trade(
    *, direction: Direction, entry_close: Decimal, entry_at: datetime, swings: Iterable[Swing]
) -> HypotheticalTrade:
    """Lock a material E1 at its confirmed close, or wait for valid structure."""
    if not isinstance(direction, Direction):
        raise TypeError("direction must be Direction.LONG or Direction.SHORT")
    entry = _decimal(entry_close)
    entry_at = _utc(entry_at)
    needed_kind = "LOW" if direction is Direction.LONG else "HIGH"
    candidates = [
        swing for swing in swings
        if swing.confirmed and swing.kind == needed_kind
        and _utc(swing.confirmed_at) <= entry_at
        and ((direction is Direction.LONG and _decimal(swing.price) < entry)
             or (direction is Direction.SHORT and _decimal(swing.price) > entry))
    ]
    if not candidates:
        return HypotheticalTrade(direction, entry, entry_at, None, None, None, TradeStatus.WAIT_STRUCTURE)
    stop = max(candidates, key=lambda swing: _utc(swing.confirmed_at)).price
    risk = entry - stop if direction is Direction.LONG else stop - entry
    target = entry + risk if direction is Direction.LONG else entry - risk
    return HypotheticalTrade(
        direction, entry, entry_at, stop, target, entry_at + HYPOTHETICAL_TRADE_EXPIRY, TradeStatus.READY,
    )


def resolve_hypothetical_outcome(
    trade: HypotheticalTrade, bars: Sequence[OrderedBar], *, evaluated_at: datetime
) -> Outcome:
    """Resolve only from caller-ordered finest bars; never infer OHLC order."""
    evaluated_at = _utc(evaluated_at)
    if trade.status is TradeStatus.WAIT_STRUCTURE:
        return Outcome.OPEN
    assert trade.stop is not None and trade.target is not None and trade.expires_at is not None
    previous_at: datetime | None = None
    for bar in bars:
        source_at = _utc(bar.source_at)
        if previous_at is not None and source_at < previous_at:
            raise ValueError("bars must be supplied in chronological order")
        previous_at = source_at
        if source_at < trade.entry_at or source_at > trade.expires_at or source_at > evaluated_at:
            continue
        hit_target = bar.high >= trade.target if trade.direction is Direction.LONG else bar.low <= trade.target
        hit_stop = bar.low <= trade.stop if trade.direction is Direction.LONG else bar.high >= trade.stop
        if hit_target and hit_stop:
            return Outcome.AMBIGUOUS
        if hit_target:
            return Outcome.WIN
        if hit_stop:
            return Outcome.LOSE
    return Outcome.EXPIRED if evaluated_at >= trade.expires_at else Outcome.OPEN


def route_ai_review(
    *, stage: str, baseline_direction: Direction | None = None,
    incremental_direction: Direction | None = None, source_conflict: bool = False,
    evidence_invalid: bool = False,
) -> ReviewRoute:
    """Choose one bounded reviewer. The caller owns any later human workflow."""
    if stage == "LIQ_BASELINE":
        return ReviewRoute.SOL
    if stage != "E1_DELTA":
        raise ValueError("stage must be LIQ_BASELINE or E1_DELTA")
    if source_conflict or evidence_invalid:
        return ReviewRoute.SOL_REVIEW
    if baseline_direction is not None and incremental_direction is not None and baseline_direction != incremental_direction:
        return ReviewRoute.SOL_REVIEW
    return ReviewRoute.TERRA


def directional_telegram_estimate(*, direction: Direction, confidence: Decimal) -> str:
    """Label uncalibrated confidence truthfully while preserving direction."""
    confidence = _decimal(confidence)
    if not Decimal("0") <= confidence <= Decimal("1"):
        raise ValueError("confidence must be between zero and one")
    percent = int((confidence * Decimal("100")).quantize(Decimal("1")))
    return f"AI ESTIMATE ONLY — NOT A CALIBRATED WIN RATE | {direction.value} WIN%: {percent}%"
