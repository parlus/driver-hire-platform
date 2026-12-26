"""Unit tests for backend.logic.fare."""

from datetime import datetime, timezone
from decimal import Decimal
import pytest

from backend.logic.fare import (
    CouponInput,
    FareLineItem,
    PricingRuleInput,
    calculate_coupon_discount,
    calculate_fare,
    is_night_time,
    trip_overlaps_night,
)


def _sample_rule() -> PricingRuleInput:
    """Matches Nihar's placeholder seed (waiting_charge=50/hr, night_charge=100 flat)."""
    return PricingRuleInput(
        rule_id="rule-bbsr-01",
        zone_id="zone-bbsr-01",
        hourly_rate=Decimal("120.00"),
        km_rate=Decimal("12.00"),
        night_charge=Decimal("100.00"),
        waiting_charge=Decimal("50.00"),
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
    assert (
        trip_overlaps_night(
            datetime(2026, 12, 26, 10, 0),
            datetime(2026, 12, 26, 15, 0),
        )
        is False
    )
    assert (
        trip_overlaps_night(
            datetime(2026, 12, 26, 20, 0),
            datetime(2026, 12, 26, 23, 0),
        )
        is True
    )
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


def test_calculate_coupon_discount_percent_flat_and_config_limits() -> None:
    now = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
    # Default discount_type is "flat"
    default_flat = CouponInput(
        coupon_id="cpn-flat",
        code="FLAT50",
        value=Decimal("50"),
        valid_from=datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc),
        valid_to=datetime(2026, 12, 31, 23, 59, tzinfo=timezone.utc),
    )
    assert calculate_coupon_discount(Decimal("200"), default_flat, as_of=now).discount_amount == Decimal("50.00")

    # Config cap: 15% of 500 = 75, capped to 40
    pct_capped = calculate_coupon_discount(
        Decimal("500.00"),
        _sample_coupon("percent", Decimal("15")),
        as_of=now,
        max_discount_amount=Decimal("40.00"),
    )
    assert pct_capped.applied is True
    assert pct_capped.discount_amount == Decimal("40.00")

    # Config min booking amount
    below_min = calculate_coupon_discount(
        Decimal("100.00"),
        _sample_coupon("flat", Decimal("25")),
        as_of=now,
        min_booking_amount=Decimal("250.00"),
    )
    assert below_min.applied is False
    assert below_min.reason == "below_min_booking_amount"

    # Never exceeds subtotal
    flat_cap = calculate_coupon_discount(Decimal("50.00"), _sample_coupon("flat", Decimal("120")), as_of=now)
    assert flat_cap.discount_amount == Decimal("50.00")

    # Old non-enum names rejected
    with pytest.raises(ValueError, match="discount_type"):
        calculate_coupon_discount(Decimal("100"), _sample_coupon("percentage", Decimal("10")), as_of=now)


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


def test_calculate_fare_default_hourly_with_per_hour_waiting_and_pause() -> None:
    rule = _sample_rule()
    result = calculate_fare(
        rule,
        duration_hours=Decimal("1.5"),  # clamped to min_hours=2 -> 240.00
        waiting_minutes=90,
        free_waiting_minutes=15,
        paused_waiting_minutes=15,  # billable = 60 min = 1 hr -> 50.00
        start_time=datetime(2026, 12, 26, 21, 30, tzinfo=timezone.utc),
        end_time=datetime(2026, 12, 26, 23, 0, tzinfo=timezone.utc),  # night -> 100.00
        toll_amount=Decimal("20.00"),
        other_amount=Decimal("10.00"),
        tax_rate=Decimal("0.05"),
        coupon=_sample_coupon("percent", Decimal("10")),
        as_of=datetime(2026, 12, 26, 21, 30, tzinfo=timezone.utc),
    )

    assert result.fare_type == "hourly"
    assert result.base_amount == Decimal("240.00")
    assert result.km_amount == Decimal("0.00")
    assert result.waiting_amount == Decimal("50.00")
    assert result.night_amount == Decimal("100.00")
    assert result.toll_amount == Decimal("20.00")
    assert result.other_amount == Decimal("10.00")
    assert result.subtotal == Decimal("420.00")
    assert result.discount_amount == Decimal("42.00")
    assert result.taxable_amount == Decimal("378.00")
    assert result.tax_amount == Decimal("18.90")
    assert result.total_fare == Decimal("396.90")
    assert any(item.item_type == "hourly" for item in result.line_items)
    assert any(item.item_type == "discount" and item.amount == Decimal("-42.00") for item in result.line_items)
    assert sum((item.amount for item in result.line_items), Decimal("0.00")) == result.total_fare


def test_calculate_fare_per_km_day_and_return_trip() -> None:
    rule = _sample_rule()
    per_km = calculate_fare(
        rule,
        fare_type="per_km",
        distance_km=Decimal("10"),  # 120.00
        waiting_minutes=30,
        paused_waiting_minutes=60,  # clamped to 0, never negative
        min_zone_fare=Decimal("200.00"),
    )
    assert per_km.base_amount == Decimal("0.00")
    assert per_km.km_amount == Decimal("120.00")
    assert per_km.waiting_amount == Decimal("0.00")
    assert per_km.min_fare_applied is True
    assert per_km.subtotal == Decimal("200.00")
    assert sum((item.amount for item in per_km.line_items), Decimal("0.00")) == per_km.total_fare

    day = calculate_fare(rule, fare_type="day", duration_hours=Decimal("5"))
    assert day.base_amount == Decimal("960.00")  # default 8 hrs * 120
    assert day.total_fare == Decimal("960.00")

    ret = calculate_fare(
        rule,
        fare_type="return_trip",
        duration_hours=Decimal("3"),  # 3 * 120 = 360
        distance_km=Decimal("20"),  # 20 * 12 = 240
        apply_return_allowance=True,  # +80
        waiting_minutes=30,
        waiting_fare_paused=True,
    )
    assert ret.base_amount == Decimal("360.00")
    assert ret.km_amount == Decimal("240.00")
    assert ret.return_amount == Decimal("80.00")
    assert ret.waiting_amount == Decimal("0.00")
    assert ret.total_fare == Decimal("680.00")
    assert sum((item.amount for item in ret.line_items), Decimal("0.00")) == ret.total_fare


def test_calculate_fare_validation_and_numeric_12_2() -> None:
    rule = _sample_rule()
    with pytest.raises(ValueError, match="fare_type"):
        calculate_fare(rule, fare_type="combined")
    with pytest.raises(ValueError, match="waiting_minutes"):
        calculate_fare(rule, waiting_minutes=-1)
    with pytest.raises(ValueError, match="free_waiting_minutes"):
        calculate_fare(rule, free_waiting_minutes=-1)
    with pytest.raises(ValueError, match="paused_waiting_minutes"):
        calculate_fare(rule, paused_waiting_minutes=-1)
    with pytest.raises(ValueError, match="tax_rate"):
        calculate_fare(rule, tax_rate=Decimal("1.5"))
    with pytest.raises(ValueError, match="item_type"):
        FareLineItem(item_type="invalid", description="bad", amount=Decimal("1.00"))
    with pytest.raises(ValueError, match="NUMERIC\\(12, 2\\)"):
        calculate_fare(rule, toll_amount=Decimal("10000000000.00"))
