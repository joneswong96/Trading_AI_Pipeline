from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from project_a.v1_policy import (
    CaseStatus, Direction, HypotheticalTrade, OrderedBar, Outcome, ReviewRoute,
    Swing, TradeStatus, create_hypothetical_trade, directional_telegram_estimate,
    group_liquidity_touch, resolve_hypothetical_outcome, route_ai_review,
)


UTC = timezone.utc
T0 = datetime(2026, 7, 30, 0, 0, tzinfo=UTC)


def test_touch_window_boundary_is_inclusive_and_retouch_does_not_reset_clock():
    first = group_liquidity_touch(None, level_id="L1", level_version="9", source_at=T0).case
    retouch = group_liquidity_touch(first, level_id="L1", level_version="9", source_at=T0 + timedelta(minutes=9)).case
    boundary = group_liquidity_touch(retouch, level_id="L1", level_version="9", source_at=T0 + timedelta(seconds=600))
    assert boundary.same_case and boundary.case.first_touch_at == T0
    successor = group_liquidity_touch(boundary.case, level_id="L1", level_version="9", source_at=T0 + timedelta(seconds=601))
    assert successor.case.generation == 2
    assert successor.superseded is not None and successor.superseded.status is CaseStatus.SUPERSEDED


def test_different_level_or_version_never_merges():
    first = group_liquidity_touch(None, level_id="L1", level_version="9", source_at=T0).case
    other = group_liquidity_touch(first, level_id="L2", level_version="9", source_at=T0 + timedelta(seconds=1))
    changed_version = group_liquidity_touch(first, level_id="L1", level_version="10", source_at=T0 + timedelta(seconds=1))
    assert not other.same_case and other.case.generation == 1
    assert not changed_version.same_case and changed_version.case.generation == 1


@pytest.mark.parametrize(("direction", "swings", "stop", "target"), [
    (Direction.LONG, [Swing(Decimal("99"), T0, "LOW")], Decimal("99"), Decimal("101")),
    (Direction.SHORT, [Swing(Decimal("101"), T0, "HIGH")], Decimal("101"), Decimal("99")),
])
def test_material_e1_locks_close_and_builds_one_r_trade(direction, swings, stop, target):
    trade = create_hypothetical_trade(direction=direction, entry_close=Decimal("100"), entry_at=T0, swings=swings)
    assert trade.status is TradeStatus.READY
    assert trade.entry == Decimal("100") and trade.stop == stop and trade.target == target
    assert trade.expires_at == T0 + timedelta(hours=24)


def test_latest_confirmed_valid_structure_is_selected():
    trade = create_hypothetical_trade(
        direction=Direction.LONG,
        entry_close=Decimal("100"),
        entry_at=T0,
        swings=[
            Swing(Decimal("97"), T0 - timedelta(minutes=2), "LOW"),
            Swing(Decimal("99"), T0 - timedelta(minutes=1), "LOW"),
            Swing(Decimal("98"), T0 + timedelta(minutes=1), "LOW"),
        ],
    )
    assert trade.stop == Decimal("99")
    assert trade.target == Decimal("101")


def test_missing_valid_structure_waits_without_fabricating_trade():
    trade = create_hypothetical_trade(
        direction=Direction.LONG, entry_close=Decimal("100"), entry_at=T0,
        swings=[Swing(Decimal("101"), T0, "LOW"), Swing(Decimal("98"), T0, "HIGH")],
    )
    assert trade.status is TradeStatus.WAIT_STRUCTURE
    assert trade.stop is trade.target is trade.expires_at is None


def test_outcomes_use_ordered_finest_bars_and_do_not_guess_double_touch_order():
    trade = create_hypothetical_trade(
        direction=Direction.LONG, entry_close=Decimal("100"), entry_at=T0,
        swings=[Swing(Decimal("99"), T0, "LOW")],
    )
    assert resolve_hypothetical_outcome(trade, [OrderedBar(T0, Decimal("101"), Decimal("100"))], evaluated_at=T0) is Outcome.WIN
    assert resolve_hypothetical_outcome(trade, [OrderedBar(T0, Decimal("100"), Decimal("99"))], evaluated_at=T0) is Outcome.LOSE
    assert resolve_hypothetical_outcome(trade, [OrderedBar(T0, Decimal("101"), Decimal("99"))], evaluated_at=T0) is Outcome.AMBIGUOUS
    assert resolve_hypothetical_outcome(trade, [], evaluated_at=T0 + timedelta(hours=24)) is Outcome.EXPIRED
    with pytest.raises(ValueError, match="chronological"):
        resolve_hypothetical_outcome(trade, [OrderedBar(T0 + timedelta(seconds=2), Decimal("100"), Decimal("100")), OrderedBar(T0 + timedelta(seconds=1), Decimal("100"), Decimal("100"))], evaluated_at=T0 + timedelta(seconds=2))


def test_ai_review_routing_is_bounded_and_escalates_only_defined_conditions():
    assert route_ai_review(stage="LIQ_BASELINE") is ReviewRoute.SOL
    assert route_ai_review(stage="E1_DELTA", baseline_direction=Direction.LONG, incremental_direction=Direction.LONG) is ReviewRoute.TERRA
    assert route_ai_review(stage="E1_DELTA", baseline_direction=Direction.LONG, incremental_direction=Direction.SHORT) is ReviewRoute.SOL_REVIEW
    assert route_ai_review(stage="E1_DELTA", source_conflict=True) is ReviewRoute.SOL_REVIEW
    assert route_ai_review(stage="E1_DELTA", evidence_invalid=True) is ReviewRoute.SOL_REVIEW


def test_directional_telegram_label_is_an_ai_estimate_not_a_claimed_win_rate():
    message = directional_telegram_estimate(direction=Direction.SHORT, confidence=Decimal("0.68"))
    assert "AI ESTIMATE ONLY" in message and "NOT A CALIBRATED WIN RATE" in message
    assert "SHORT WIN%: 68%" in message
