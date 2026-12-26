"""Unit tests for backend.logic.cancellation."""

from datetime import datetime, timezone
from decimal import Decimal
import pytest

from backend.logic.cancellation import (
    CancellationPolicyInput,
    calculate_cancellation_and_refund,
    calculate_cancellation_fee,
    calculate_refund_amount,
    select_active_policy,
)


def _policy(
    policy_id: str = "pol-1",
    zone_id: str = "zone-bbsr-01",
    applies_to: str = "customer",
    free_minutes: int = 5,
    fee_amount: Decimal = Decimal("100.00"),
    effective_from: datetime | None = None,
) -> CancellationPolicyInput:
    return CancellationPolicyInput(
        policy_id=policy_id,
        zone_id=zone_id,
        applies_to=applies_to,
        free_minutes=free_minutes,
        fee_amount=fee_amount,
        effective_from=effective_from or datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc),
    )


def test_select_active_policy_picks_latest_effective() -> None:
    old = _policy("pol-old", effective_from=datetime(2026, 11, 1, tzinfo=timezone.utc))
    current = _policy("pol-cur", effective_from=datetime(2026, 12, 10, tzinfo=timezone.utc))
    future = _policy("pol-fut", effective_from=datetime(2027, 1, 1, tzinfo=timezone.utc))
    other_zone = _policy("pol-other", zone_id="zone-ctc-01")

    picked = select_active_policy(
        [old, current, future, other_zone],
        zone_id="zone-bbsr-01",
        applies_to="customer",
        as_of=datetime(2026, 12, 26, tzinfo=timezone.utc),
    )
    assert picked is not None
    assert picked.policy_id == "pol-cur"

    none_found = select_active_policy([old], "zone-puri", "customer", datetime(2026, 12, 26, tzinfo=timezone.utc))
    assert none_found is None


def test_calculate_cancellation_fee_free_and_charged() -> None:
    policy = _policy(free_minutes=5, fee_amount=Decimal("100.00"))
    booked = datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc)

    free_fee, elapsed, is_free = calculate_cancellation_fee(
        policy, booked, datetime(2026, 12, 26, 10, 5, tzinfo=timezone.utc)
    )
    assert free_fee == Decimal("0.00")
    assert elapsed == 5
    assert is_free is True

    charged_fee, elapsed2, is_free2 = calculate_cancellation_fee(
        policy, booked, datetime(2026, 12, 26, 10, 12, tzinfo=timezone.utc), fare_amount=Decimal("80.00")
    )
    assert charged_fee == Decimal("80.00")  # capped at fare_amount
    assert elapsed2 == 12
    assert is_free2 is False


def test_calculate_refund_amount_and_combined() -> None:
    assert calculate_refund_amount(Decimal("500.00"), Decimal("100.00")) == Decimal("400.00")
    assert calculate_refund_amount(Decimal("80.00"), Decimal("100.00")) == Decimal("0.00")
    assert (
        calculate_refund_amount(Decimal("500.00"), Decimal("100.00"), already_refunded=Decimal("250.00"))
        == Decimal("150.00")
    )

    res = calculate_cancellation_and_refund(
        _policy(free_minutes=5, fee_amount=Decimal("100.00")),
        datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc),
        datetime(2026, 12, 26, 10, 20, tzinfo=timezone.utc),
        paid_amount=Decimal("450.00"),
    )
    assert res.cancel_fee == Decimal("100.00")
    assert res.refund_amount == Decimal("350.00")


def test_cancellation_validation_errors() -> None:
    policy = _policy()
    with pytest.raises(ValueError, match="cancelled_at"):
        calculate_cancellation_fee(
            policy,
            datetime(2026, 12, 26, 10, 10, tzinfo=timezone.utc),
            datetime(2026, 12, 26, 10, 5, tzinfo=timezone.utc),
        )
    with pytest.raises(ValueError, match="already_refunded"):
        calculate_refund_amount(Decimal("100.00"), Decimal("0.00"), already_refunded=Decimal("120.00"))
