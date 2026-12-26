"""Unit tests for backend.logic.fare."""

from datetime import datetime, timezone
from decimal import Decimal
import pytest

from backend.logic.fare import (
    CouponInput,
    PricingRuleInput,
    calculate_coupon_discount,
    calculate_fare,
    is_night_time,
    trip_overlaps_night,
)


def _sample_rule() -> PricingRuleInput:
    return PricingRuleInput(
        rule_id="rule-bbsr-01",
        zone_id="zone-bbsr-01",
        hourly_rate=Decimal("150.00"),
        km_rate=Decimal("12.00"),
        night_charge=Decimal("100.00"),
        waiting_charge=Decimal("2.00"),
        return_allowance=Decimal("80.00"),
        min_hours=Decimal("2"),
    )


def _sample_coupon(
    discount_type: str = "percent",
    value: Decimal = Decimal("10"),
    usage_limit: int | None = 5,
) -> CouponInput:
    return CouponInput(
        coupon_id="cpn-01",
        code="BBSR10",
        discount_type=discount_type,
        value=value,
        valid_from=datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc),
        valid_to=datetime(2026, 12, 31, 23, 59, tzinfo=timezone.utc),
        usage_limit=usage_limit,
    )


def test_is_night_time_wraps_midnight() -> None:
    assert is_night_time(datetime(2026, 12, 26, 22, 0)) is True
    assert is_night_time(datetime(2026, 12, 26, 2, 30)) is True
    assert is_night_time(datetime(2026, 12, 26, 6, 0)) is False
    assert is_night_time(datetime(2026, 12, 26, 14, 0)) is False


def test_trip_overlaps_night_crossing_window() -> None:
    # Daytime only
    assert (
        trip_overlaps_night(
            datetime(2026, 12, 26, 10, 0),
            datetime(2026, 12, 26, 15, 0),
        )
        is False
    )
    # Starts day, crosses 22:00
    assert (
        trip_overlaps_night(
            datetime(2026, 12, 26, 20, 0),
            datetime(2026, 12, 26, 23, 0),
        )
        is True
    )
    # Starts day, ends next morning after 06:00 (passes full night)
    assert (
        trip_overlaps_night(
            datetime(2026, 12, 26, 19, 0),
            datetime(2026, 12, 27, 8, 0),
        )
        is True
    )


def test_trip_overlaps_night_invalid_order() -> None:
    with pytest.raises(ValueError, match="end_time"):
        trip_overlaps_night(
            datetime(2026, 12, 26, 12, 0),
            datetime(2026, 12, 26, 11, 0),
        )


def test_calculate_coupon_discount_percent_and_flat() -> None:
    now = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
    pct = calculate_coupon_discount(Decimal("500.00"), _sample_coupon("percent", Decimal("15")), as_of=now)
    assert pct.applied is True
    assert pct.discount_amount == Decimal("75.00")

    flat_cap = calculate_coupon_discount(Decimal("50.00"), _sample_coupon("flat", Decimal("120")), as_of=now)
    assert flat_cap.applied is True
    assert flat_cap.discount_amount == Decimal("50.00")


def test_calculate_coupon_discount_expired_not_started_and_limit() -> None:
    coupon = _sample_coupon(usage_limit=2)
    before = calculate_coupon_discount(
        Decimal("300"), coupon, as_of=datetime(2026, 11, 30, 0, 0, tzinfo=timezone.utc)
    )
    assert before.applied is False
    assert before.reason == "coupon_not_yet_valid"

    after = calculate_coupon_discount(
        Decimal("300"), coupon, as_of=datetime(2027, 1, 2, 0, 0, tzinfo=timezone.utc)
    )
    assert after.applied is False
    assert after.reason == "coupon_expired"

    limit = calculate_coupon_discount(
        Decimal("300"), coupon, usage_count=2, as_of=datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
    )
    assert limit.applied is False
    assert limit.reason == "usage_limit_reached"


def test_calculate_fare_combined_full_breakdown() -> None:
    rule = _sample_rule()
    coupon = _sample_coupon("percent", Decimal("10"))
    result = calculate_fare(
        rule,
        fare_type="combined",
        duration_hours=Decimal("1.5"),  # clamped up to min_hours=2 -> 300.00
        distance_km=Decimal("20"),  # 20 * 12 = 240.00
        waiting_minutes=15,  # 15 * 2 = 30.00
        start_time=datetime(2026, 12, 26, 21, 30, tzinfo=timezone.utc),
        end_time=datetime(2026, 12, 26, 23, 0, tzinfo=timezone.utc),  # night -> 100.00
        include_return_allowance=True,  # 80.00
        tax_rate=Decimal("0.05"),
        coupon=coupon,
        as_of=datetime(2026, 12, 26, 21, 30, tzinfo=timezone.utc),
    )

    assert result.base_amount == Decimal("300.00")
    assert result.km_amount == Decimal("240.00")
    assert result.waiting_amount == Decimal("30.00")
    assert result.night_amount == Decimal("100.00")
    assert result.return_amount == Decimal("80.00")
    assert result.subtotal == Decimal("750.00")
    assert result.discount_amount == Decimal("75.00")
    assert result.taxable_amount == Decimal("675.00")
    assert result.tax_amount == Decimal("33.75")
    assert result.total_fare == Decimal("708.75")
    assert result.min_fare_applied is False
    assert sum((item.amount for item in result.line_items), Decimal("0.00")) == result.total_fare


def test_calculate_fare_hourly_per_km_and_waiting_paused() -> None:
    rule = _sample_rule()
    hourly = calculate_fare(
        rule,
        fare_type="hourly",
        duration_hours=Decimal("3"),
        distance_km=Decimal("50"),  # ignored for hourly
        waiting_minutes=20,
        waiting_fare_paused=True,  # Breakdown Assist pause
    )
    assert hourly.base_amount == Decimal("450.00")
    assert hourly.km_amount == Decimal("0.00")
    assert hourly.waiting_amount == Decimal("0.00")
    assert hourly.total_fare == Decimal("450.00")

    per_km = calculate_fare(
        rule,
        fare_type="per_km",
        duration_hours=Decimal("3"),  # ignored for per_km
        distance_km=Decimal("10"),
        waiting_minutes=20,
        paused_waiting_minutes=12,  # 8 billable mins * 2 = 16
        min_zone_fare=Decimal("200.00"),
    )
    assert per_km.base_amount == Decimal("0.00")
    assert per_km.km_amount == Decimal("120.00")
    assert per_km.waiting_amount == Decimal("16.00")
    assert per_km.min_fare_applied is True
    assert per_km.subtotal == Decimal("200.00")
    assert sum((item.amount for item in per_km.line_items), Decimal("0.00")) == per_km.total_fare


def test_calculate_fare_validation_errors() -> None:
    rule = _sample_rule()
    with pytest.raises(ValueError, match="fare_type"):
        calculate_fare(rule, fare_type="unknown")
    with pytest.raises(ValueError, match="waiting_minutes"):
        calculate_fare(rule, waiting_minutes=-1)
    with pytest.raises(ValueError, match="tax_rate"):
        calculate_fare(rule, tax_rate=Decimal("1.5"))
