"""Driver trust score calculation logic.

ER Diagram v2 references (read-only contract):
- TRUST_SCORE (Phase 7): driver_id, score, flag_status, last_calculated_at
- Signals sourced from:
  * DRIVER_PROFILE.rating_avg (Phase 2)
  * DRIVER_DOCUMENT / VERIFICATION_CHECK (Phases 2, 9)
  * DRIVER_BADGE (Phase 2)
  * TRIP / DRIVER_ASSIGNMENT (Phases 3, 4)
  * ALERT (Phase 4)
  * COMPLAINT / SUSPENSION (Phase 7)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from ._money import round_money, to_decimal


@dataclass(frozen=True)
class TrustScoreSignals:
    """Aggregated driver signals passed by Rasid's / Tarun's services."""

    rating_avg: Optional[Decimal] = None  # 1.0 to 5.0 or None for new drivers
    completed_trips: int = 0
    cancelled_assignments: int = 0
    expired_docs_count: int = 0
    rejected_docs_count: int = 0
    complaint_count: int = 0
    safety_alert_count: int = 0
    suspension_count: int = 0
    badge_count: int = 0


@dataclass(frozen=True)
class TrustScoreWeights:
    """Configurable scoring weights and penalties (0..100 scale).

    Confirm final policy values with Rasid and ops admins before production.
    """

    base_score: Decimal = Decimal("75")
    neutral_rating: Decimal = Decimal("4.0")
    rating_multiplier: Decimal = Decimal("10")  # +/-10 pts per star from neutral
    trip_completion_bonus_each: Decimal = Decimal("0.5")
    trip_completion_bonus_cap: Decimal = Decimal("10")
    badge_bonus_each: Decimal = Decimal("2")
    badge_bonus_cap: Decimal = Decimal("6")
    cancellation_penalty_each: Decimal = Decimal("3")
    expired_doc_penalty_each: Decimal = Decimal("12")
    rejected_doc_penalty_each: Decimal = Decimal("15")
    complaint_penalty_each: Decimal = Decimal("10")
    safety_alert_penalty_each: Decimal = Decimal("8")
    suspension_penalty_each: Decimal = Decimal("20")


@dataclass(frozen=True)
class TrustScoreResult:
    """Output ready to persist into TRUST_SCORE (Phase 7)."""

    score: Decimal
    flag_status: str  # normal | watch | flagged | critical
    breakdown: dict[str, Decimal]
    last_calculated_at: datetime


def determine_flag_status(
    score: Decimal | int | float | str,
    *,
    watch_below: Decimal = Decimal("70"),
    flagged_below: Decimal = Decimal("50"),
    critical_below: Decimal = Decimal("30"),
) -> str:
    """Map a 0..100 trust score to a review queue flag status.

    Confirm final enum names with Nihar and Rasid.
    """
    value = to_decimal(score, "score")
    if value < Decimal("0") or value > Decimal("100"):
        raise ValueError("score must be between 0 and 100.")
    if value < critical_below:
        return "critical"
    if value < flagged_below:
        return "flagged"
    if value < watch_below:
        return "watch"
    return "normal"


def _validate_signals(signals: TrustScoreSignals) -> None:
    if signals.rating_avg is not None:
        rating = to_decimal(signals.rating_avg, "rating_avg")
        if rating < Decimal("1") or rating > Decimal("5"):
            raise ValueError("rating_avg must be between 1 and 5.")
    for field_name in (
        "completed_trips",
        "cancelled_assignments",
        "expired_docs_count",
        "rejected_docs_count",
        "complaint_count",
        "safety_alert_count",
        "suspension_count",
        "badge_count",
    ):
        value = getattr(signals, field_name)
        if value < 0:
            raise ValueError(f"{field_name} cannot be negative.")


def calculate_trust_score(
    signals: TrustScoreSignals,
    *,
    weights: Optional[TrustScoreWeights] = None,
    as_of: Optional[datetime] = None,
) -> TrustScoreResult:
    """Calculate a deterministic 0..100 trust score and flag status."""
    _validate_signals(signals)
    w = weights or TrustScoreWeights()
    calculated_at = as_of or datetime.now(timezone.utc)

    rating_adjustment = Decimal("0")
    if signals.rating_avg is not None:
        rating = to_decimal(signals.rating_avg, "rating_avg")
        rating_adjustment = round_money((rating - w.neutral_rating) * w.rating_multiplier)

    trip_bonus = round_money(
        min(
            to_decimal(signals.completed_trips) * w.trip_completion_bonus_each,
            w.trip_completion_bonus_cap,
        )
    )
    badge_bonus = round_money(
        min(
            to_decimal(signals.badge_count) * w.badge_bonus_each,
            w.badge_bonus_cap,
        )
    )
    cancellation_penalty = round_money(
        -to_decimal(signals.cancelled_assignments) * w.cancellation_penalty_each
    )
    expired_doc_penalty = round_money(
        -to_decimal(signals.expired_docs_count) * w.expired_doc_penalty_each
    )
    rejected_doc_penalty = round_money(
        -to_decimal(signals.rejected_docs_count) * w.rejected_doc_penalty_each
    )
    complaint_penalty = round_money(
        -to_decimal(signals.complaint_count) * w.complaint_penalty_each
    )
    safety_alert_penalty = round_money(
        -to_decimal(signals.safety_alert_count) * w.safety_alert_penalty_each
    )
    suspension_penalty = round_money(
        -to_decimal(signals.suspension_count) * w.suspension_penalty_each
    )

    breakdown: dict[str, Decimal] = {
        "base": round_money(w.base_score),
        "rating_adjustment": rating_adjustment,
        "trip_completion_bonus": trip_bonus,
        "badge_bonus": badge_bonus,
        "cancellation_penalty": cancellation_penalty,
        "expired_doc_penalty": expired_doc_penalty,
        "rejected_doc_penalty": rejected_doc_penalty,
        "complaint_penalty": complaint_penalty,
        "safety_alert_penalty": safety_alert_penalty,
        "suspension_penalty": suspension_penalty,
    }

    raw_total = sum(breakdown.values(), Decimal("0"))
    clamped_score = round_money(max(Decimal("0"), min(Decimal("100"), raw_total)))

    return TrustScoreResult(
        score=clamped_score,
        flag_status=determine_flag_status(clamped_score),
        breakdown=breakdown,
        last_calculated_at=calculated_at,
    )
