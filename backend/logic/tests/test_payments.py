"""Unit tests for backend.logic.payments."""

from decimal import Decimal
import pytest

from backend.logic.payments import calculate_payment_split, calculate_payout_summary


def test_calculate_payment_split_exact_sum() -> None:
    split = calculate_payment_split(Decimal("100.00"), Decimal("0.15"))
    assert split.commission == Decimal("15.00")
    assert split.driver_earning == Decimal("85.00")
    assert split.commission + split.driver_earning == split.amount


def test_calculate_payment_split_with_tax_and_rounding() -> None:
    split = calculate_payment_split(
        Decimal("333.33"),
        Decimal("0.15"),
        tax_amount=Decimal("15.87"),
    )
    assert split.commissionable_amount == Decimal("317.46")
    assert split.commission == Decimal("47.62")
    assert split.driver_earning == Decimal("269.84")
    assert split.commission + split.driver_earning + split.tax_amount == split.amount


def test_calculate_payment_split_invalid_tax() -> None:
    with pytest.raises(ValueError, match="tax_amount"):
        calculate_payment_split(Decimal("100.00"), Decimal("0.10"), tax_amount=Decimal("150.00"))


def test_calculate_payout_summary() -> None:
    eligible = calculate_payout_summary(
        [Decimal("250.50"), Decimal("349.50")],
        settled_payouts=[Decimal("100.00")],
        min_payout_amount=Decimal("500.00"),
    )
    assert eligible.total_earnings == Decimal("600.00")
    assert eligible.already_settled == Decimal("100.00")
    assert eligible.available_amount == Decimal("500.00")
    assert eligible.is_eligible is True

    below_min = calculate_payout_summary(
        [Decimal("200.00")],
        settled_payouts=[Decimal("250.00")],
        min_payout_amount=Decimal("100.00"),
    )
    assert below_min.available_amount == Decimal("0.00")
    assert below_min.is_eligible is False
