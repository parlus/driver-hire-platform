"""Driver rating average calculation logic.

ER Diagram v2 references (read-only contract):
- RATING (Phase 6): rating_id, trip_id, from_user_id, to_user_id, stars, review
- DRIVER_PROFILE (Phase 2): rating_avg
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable, Optional

from ._money import to_decimal


@dataclass(frozen=True)
class RatingSummary:
    """Summary of ratings for a driver."""

    average: Optional[Decimal]
    count: int
    distribution: dict[int, int]  # keys 1..5


def validate_stars(stars: int) -> int:
    """Validate that a star rating is an integer from 1 to 5."""
    if isinstance(stars, bool) or not isinstance(stars, int):
        raise ValueError("stars must be an integer between 1 and 5.")
    if stars < 1 or stars > 5:
        raise ValueError("stars must be between 1 and 5.")
    return stars


def _quantize_rating(value: Decimal, precision: int) -> Decimal:
    if precision < 0:
        raise ValueError("precision cannot be negative.")
    quant = Decimal("1") if precision == 0 else Decimal("1." + "0" * precision)
    return value.quantize(quant, rounding=ROUND_HALF_UP)


def calculate_rating_average(
    stars_list: Iterable[int],
    *,
    precision: int = 2,
) -> Optional[Decimal]:
    """Calculate the average rating from a collection of 1..5 star values.

    Returns ``None`` if there are no ratings yet.
    """
    validated = [validate_stars(s) for s in stars_list]
    if not validated:
        return None
    total = Decimal(sum(validated))
    avg = total / Decimal(len(validated))
    return _quantize_rating(avg, precision)


def update_rating_average(
    current_avg: Optional[Decimal | int | float | str],
    current_count: int,
    new_stars: int,
    *,
    precision: int = 2,
) -> tuple[Decimal, int]:
    """Incrementally update a driver's average rating when a new rating arrives."""
    if current_count < 0:
        raise ValueError("current_count cannot be negative.")
    valid_stars = validate_stars(new_stars)

    if current_count == 0 or current_avg is None:
        return _quantize_rating(Decimal(valid_stars), precision), 1

    avg_dec = to_decimal(current_avg, "current_avg")
    if avg_dec < Decimal("1") or avg_dec > Decimal("5"):
        raise ValueError("current_avg must be between 1 and 5.")

    new_count = current_count + 1
    new_total = (avg_dec * Decimal(current_count)) + Decimal(valid_stars)
    return _quantize_rating(new_total / Decimal(new_count), precision), new_count


def calculate_rating_summary(
    stars_list: Iterable[int],
    *,
    precision: int = 2,
) -> RatingSummary:
    """Return average rating, total count, and 1..5 star breakdown."""
    distribution = {star: 0 for star in range(1, 6)}
    count = 0
    total = 0

    for star in stars_list:
        valid = validate_stars(star)
        distribution[valid] += 1
        count += 1
        total += valid

    average = (
        _quantize_rating(Decimal(total) / Decimal(count), precision)
        if count > 0
        else None
    )
    return RatingSummary(average=average, count=count, distribution=distribution)
