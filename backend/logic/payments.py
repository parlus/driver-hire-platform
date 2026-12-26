"""Commission split and driver payout summary logic.

ER Diagram v2 references (read-only contract):
- PAYMENT (Phase 6): payment_id, trip_id, amount, commission, driver_earning, status
- PAYOUT (Phase 6): payout_id, driver_id, amount, status
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable

from ._money import ZERO, ensure_non_negative, ensure_rate, round_money


@dataclass(frozen=True)
class PaymentSplit:
    """Commission and driver earning breakdown for a PAYMENT row."""

    amount: Decimal
    tax_amount: Decimal
    commissionable_amount: Decimal
    commission_rate: Decimal
    commission: Decimal
    driver_earning: Decimal


@dataclass(frozen=True)
class PayoutSummary:
    """Driver payout calculation summary ready for PAYOUT creation."""

    total_earnings: Decimal
    already_settled: Decimal
    available_amount: Decimal
    min_payout_amount: Decimal
    is_eligible: bool


def calculate_payment_split(
    amount: Decimal | int | float | str,
    commission_rate: Decimal | int | float | str,
    *,
    tax_amount: Decimal | int | float | str = ZERO,
) -> PaymentSplit:
    """Split a payment into platform commission and driver earning.

    ``commissionable_amount = amount - tax_amount``
    ``commission = round(commissionable_amount * commission_rate)``
    ``driver_earning = commissionable_amount - commission``

    So ``commission + driver_earning + tax_amount == amount`` exactly (no lost paise).
    Confirm with Rasid/Nihar whether GST is excluded before commission in final policy.
    """
    gross = round_money(ensure_non_negative(amount, "amount"))
    tax = round_money(ensure_non_negative(tax_amount, "tax_amount"))
    rate = ensure_rate(commission_rate, "commission_rate")

    if tax > gross:
        raise ValueError("tax_amount cannot exceed payment amount.")

    commissionable = round_money(gross - tax)
    commission = round_money(commissionable * rate)
    driver_earning = round_money(commissionable - commission)

    return PaymentSplit(
        amount=gross,
        tax_amount=tax,
        commissionable_amount=commissionable,
        commission_rate=rate,
        commission=commission,
        driver_earning=driver_earning,
    )


def calculate_payout_summary(
    driver_earnings: Iterable[Decimal | int | float | str],
    *,
    settled_payouts: Iterable[Decimal | int | float | str] = (),
    min_payout_amount: Decimal | int | float | str = ZERO,
) -> PayoutSummary:
    """Sum driver earnings minus already-paid/pending payouts and check eligibility."""
    total_earnings = round_money(
        sum(
            (ensure_non_negative(value, "driver_earning") for value in driver_earnings),
            ZERO,
        )
    )
    already_settled = round_money(
        sum(
            (ensure_non_negative(value, "settled_payout") for value in settled_payouts),
            ZERO,
        )
    )
    min_payout = round_money(ensure_non_negative(min_payout_amount, "min_payout_amount"))
    available = max(round_money(total_earnings - already_settled), ZERO)

    return PayoutSummary(
        total_earnings=total_earnings,
        already_settled=already_settled,
        available_amount=available,
        min_payout_amount=min_payout,
        is_eligible=available > ZERO and available >= min_payout,
    )
