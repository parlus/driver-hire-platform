"""Cancellation fee and refund calculation logic.

ER Diagram v2 references (read-only contract):
- CANCELLATION_POLICY (Phase 10): policy_id, zone_id, applies_to,
  free_minutes, fee_amount, effective_from
- BOOKING (Phase 3): cancel_fee, created_at
- PAYMENT (Phase 6): payment_id, amount, status
- REFUND (Phase 10): refund_id, payment_id, amount, reason, status
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Iterable, Optional

from ._money import ZERO, ensure_non_negative, round_money


@dataclass(frozen=True)
class CancellationPolicyInput:
    """Fields mirrored from CANCELLATION_POLICY (Phase 10)."""

    policy_id: str
    zone_id: str
    applies_to: str  # e.g. "customer", "driver", "scheduled"
    free_minutes: int
    fee_amount: Decimal
    effective_from: datetime


@dataclass(frozen=True)
class CancellationResult:
    """Calculated cancellation fee and refund amount."""

    policy_id: str
    elapsed_minutes: int
    is_free_window: bool
    cancel_fee: Decimal
    paid_amount: Decimal
    already_refunded: Decimal
    refund_amount: Decimal


def select_active_policy(
    policies: Iterable[CancellationPolicyInput],
    zone_id: str,
    applies_to: str,
    as_of: datetime,
) -> Optional[CancellationPolicyInput]:
    """Return the latest effective CANCELLATION_POLICY matching zone and actor."""
    target_actor = applies_to.strip().lower()
    candidates = [
        policy
        for policy in policies
        if policy.zone_id == zone_id
        and policy.applies_to.strip().lower() == target_actor
        and policy.effective_from <= as_of
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.effective_from)


def calculate_cancellation_fee(
    policy: CancellationPolicyInput,
    booked_at: datetime,
    cancelled_at: datetime,
    *,
    fare_amount: Optional[Decimal | int | float | str] = None,
) -> tuple[Decimal, int, bool]:
    """Calculate cancellation fee using CANCELLATION_POLICY rules.

    Returns ``(cancel_fee, elapsed_minutes, is_free_window)``.
    """
    if cancelled_at < booked_at:
        raise ValueError("cancelled_at cannot be earlier than booked_at.")
    if policy.free_minutes < 0:
        raise ValueError("policy.free_minutes cannot be negative.")

    fee_amount = round_money(ensure_non_negative(policy.fee_amount, "policy.fee_amount"))
    elapsed_seconds = (cancelled_at - booked_at).total_seconds()
    elapsed_minutes = int(elapsed_seconds // 60)

    if elapsed_minutes <= policy.free_minutes:
        return ZERO, elapsed_minutes, True

    if fare_amount is not None:
        fare_cap = round_money(ensure_non_negative(fare_amount, "fare_amount"))
        return min(fee_amount, fare_cap), elapsed_minutes, False

    return fee_amount, elapsed_minutes, False


def calculate_refund_amount(
    paid_amount: Decimal | int | float | str,
    cancel_fee: Decimal | int | float | str = ZERO,
    *,
    already_refunded: Decimal | int | float | str = ZERO,
) -> Decimal:
    """Calculate remaining refundable amount without going negative."""
    paid = round_money(ensure_non_negative(paid_amount, "paid_amount"))
    fee = round_money(ensure_non_negative(cancel_fee, "cancel_fee"))
    refunded = round_money(ensure_non_negative(already_refunded, "already_refunded"))

    if refunded > paid:
        raise ValueError("already_refunded cannot exceed paid_amount.")

    net_refundable = paid - fee - refunded
    return max(round_money(net_refundable), ZERO)


def calculate_cancellation_and_refund(
    policy: CancellationPolicyInput,
    booked_at: datetime,
    cancelled_at: datetime,
    *,
    paid_amount: Decimal | int | float | str = ZERO,
    fare_amount: Optional[Decimal | int | float | str] = None,
    already_refunded: Decimal | int | float | str = ZERO,
) -> CancellationResult:
    """Compute both BOOKING.cancel_fee and REFUND.amount in one call."""
    paid = round_money(ensure_non_negative(paid_amount, "paid_amount"))
    refunded = round_money(ensure_non_negative(already_refunded, "already_refunded"))
    cancel_fee, elapsed_minutes, is_free_window = calculate_cancellation_fee(
        policy,
        booked_at,
        cancelled_at,
        fare_amount=fare_amount,
    )
    refund_amount = calculate_refund_amount(
        paid,
        cancel_fee,
        already_refunded=refunded,
    )
    return CancellationResult(
        policy_id=policy.policy_id,
        elapsed_minutes=elapsed_minutes,
        is_free_window=is_free_window,
        cancel_fee=cancel_fee,
        paid_amount=paid,
        already_refunded=refunded,
        refund_amount=refund_amount,
    )
