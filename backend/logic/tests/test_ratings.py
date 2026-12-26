"""Unit tests for backend.logic.ratings."""

from decimal import Decimal
import pytest

from backend.logic.ratings import (
    calculate_rating_average,
    calculate_rating_summary,
    update_rating_average,
    validate_stars,
)


def test_validate_stars() -> None:
    assert validate_stars(1) == 1
    assert validate_stars(5) == 5
    with pytest.raises(ValueError):
        validate_stars(0)
    with pytest.raises(ValueError):
        validate_stars(6)
    with pytest.raises(ValueError):
        validate_stars(True)  # type: ignore[arg-type]


def test_calculate_rating_average_and_empty() -> None:
    assert calculate_rating_average([]) is None
    assert calculate_rating_average([5, 4, 4]) == Decimal("4.33")
    assert calculate_rating_average([5, 4, 5, 5], precision=1) == Decimal("4.8")


def test_update_rating_average() -> None:
    avg1, count1 = update_rating_average(None, 0, 5)
    assert (avg1, count1) == (Decimal("5.00"), 1)

    avg2, count2 = update_rating_average(avg1, count1, 4)
    assert (avg2, count2) == (Decimal("4.50"), 2)

    avg3, count3 = update_rating_average(avg2, count2, 4)
    assert (avg3, count3) == (Decimal("4.33"), 3)


def test_calculate_rating_summary() -> None:
    summary = calculate_rating_summary([5, 5, 4, 3, 5])
    assert summary.average == Decimal("4.40")
    assert summary.count == 5
    assert summary.distribution == {1: 0, 2: 0, 3: 1, 4: 1, 5: 3}
