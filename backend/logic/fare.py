"""Fare calculation and coupon discount logic.

ER Diagram v2 references (read-only contract):
- PRICING_RULE (Phase 3): rule_id, zone_id, hourly_rate, km_rate,
  night_charge, waiting_charge, return_allowance, min_hours, effective_from
- SERVICE_ZONE (Phase 9): zone_id, min_fare, is_active
- BOOKING (Phase 3): fare_type ('hourly', 'per_km', 'day', 'return_trip'; default 'hourly'),
  est_fare, return_point
- TRIP (Phase 4): distance_km, waiting_minutes, final_fare, start_time, end_time
- BREAKDOWN_ASSIST (Phase 5): waiting_fare_paused
- FARE_LINE_ITEM (Phase 10): item_type ('base', 'km', 'hourly', 'waiting', 'night',
  'return', 'tax', 'discount', 'toll', 'other'), description, amount (NUMERIC(12, 2);
  negative allowed for 'discount')
- COUPON (Phase 10): coupon_id, code, discount_type ('percent', 'flat'; default 'flat'),
  value, valid_from, valid_to, usage_limit

Default units & config (pending Rasid's final sign-off):
- PRICING_RULE.waiting_charge: per HOUR (placeholder seed: Rs 50/hr)
- PRICING_RULE.night_charge: flat per trip (placeholder seed: Rs 100/trip)
- Night window: 22:00 to 06:00
- tax_rate: 0.00 (config input; confirm GST rate with Rasid)
- free_waiting_minutes: 0 (config input)
- day_hours: 8 (default minimum hours for 'day' fare_type)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from decimal import Decimal
from typing import Optional

from ._money import ZERO, ensure_non_negative, ensure_rate, round_money, to_decimal

DEFAULT_NIGHT_START = time(22, 0)
DEFAULT_NIGHT_END = time(6, 0)
DEFAULT_FARE_TYPE = "hourly"
DEFAULT_DISCOUNT_TYPE = "flat"
DEFAULT_DAY_HOURS = Decimal("8")

VALID_FARE_TYPES = frozenset({"hourly", "per_km", "day", "return_trip"})
VALID_DISCOUNT_TYPES = frozenset({"percent", "flat"})
VALID_FARE_LINE_ITEM_TYPES = frozenset(
    {"base", "km", "hourly", "waiting", "night", "return", "tax", "discount", "toll", "other"}
)


@dataclass(frozen=True)
class PricingRuleInput:
    """Fields mirrored from PRICING_RULE (Phase 3)."""

    rule_id: str
    zone_id: str
    hourly_rate: Decimal
    km_rate: Decimal
    night_charge: Decimal = ZERO  # flat per trip (pending Rasid sign-off)
    waiting_charge: Decimal = ZERO  # per hour (pending Rasid sign-off)
    return_allowance: Decimal = ZERO
    min_hours: Decimal = Decimal("1")
    effective_from: Optional[datetime] = None


@dataclass(frozen=True)
class CouponInput:
    """Fields mirrored from COUPON (Phase 10). No unapproved ER columns added."""

    coupon_id: str
    code: str
    value: Decimal
    valid_from: datetime
    valid_to: datetime
    discount_type: str = DEFAULT_DISCOUNT_TYPE  # "percent" | "flat"
    usage_limit: Optional[int] = None


@dataclass(frozen=True)
class FareLineItem:
    """Represents one FARE_LINE_ITEM row (Phase 10).

    Negative amounts are allowed (e.g. for 'discount') so SUM(amount) == total_fare.
    """

    item_type: str
    description: str
    amount: Decimal

    def __post_init__(self) -> None:
        if self.item_type not in VALID_FARE_LINE_ITEM_TYPES:
            raise ValueError(
                f"item_type must be one of {sorted(VALID_FARE_LINE_ITEM_TYPES)}."
            )


@dataclass(frozen=True)
class CouponDiscountResult:
    """Outcome of validating and applying a COUPON."""

    applied: bool
    coupon_id: Optional[str]
    code: Optional[str]
    discount_amount: Decimal
    reason: Optional[str] = None


@dataclass(frozen=True)
class FareBreakdown:
    """Complete itemised fare output ready for BOOKING.est_fare / TRIP.final_fare."""

    fare_type: str
    rule_id: str
    base_amount: Decimal
    km_amount: Decimal
    waiting_amount: Decimal
    night_amount: Decimal
    return_amount: Decimal
    toll_amount: Decimal
    other_amount: Decimal
    subtotal: Decimal
    discount_amount: Decimal
    taxable_amount: Decimal
    tax_amount: Decimal
    total_fare: Decimal
    min_fare_applied: bool
    line_items: tuple[FareLineItem, ...]


def is_night_time(
    moment: datetime,
    night_start: time = DEFAULT_NIGHT_START,
    night_end: time = DEFAULT_NIGHT_END,
) -> bool:
    """Return True if a timestamp falls inside the night-charge window."""
    current = moment.timetz().replace(tzinfo=None)
    if night_start > night_end:
        return current >= night_start or current < night_end
    return night_start <= current < night_end


def trip_overlaps_night(
    start_time: Optional[datetime],
    end_time: Optional[datetime] = None,
    night_start: time = DEFAULT_NIGHT_START,
    night_end: time = DEFAULT_NIGHT_END,
) -> bool:
    """Return True if a trip starts, ends, or passes through the night window."""
    if start_time is None:
        return False
    if is_night_time(start_time, night_start, night_end):
        return True
    if end_time is None:
        return False
    if end_time < start_time:
        raise ValueError("end_time cannot be earlier than start_time.")
    if is_night_time(end_time, night_start, night_end):
        return True
    if end_time - start_time >= timedelta(days=1):
        return True

    for day_offset in (0, 1):
        night_marker = datetime.combine(
            (start_time + timedelta(days=day_offset)).date(),
            night_start,
            tzinfo=start_time.tzinfo,
        )
        if start_time <= night_marker < end_time:
            return True
    return False


def calculate_coupon_discount(
    subtotal: Decimal | int | float | str,
    coupon: Optional[CouponInput],
    *,
    usage_count: int = 0,
    as_of: Optional[datetime] = None,
    min_booking_amount: Optional[Decimal | int | float | str] = None,
    max_discount_amount: Optional[Decimal | int | float | str] = None,
) -> CouponDiscountResult:
    """Validate a COUPON and calculate the discount amount against subtotal.

    ``min_booking_amount`` and ``max_discount_amount`` are config inputs
    (not columns in ER v2's COUPON table).
    """
    clean_subtotal = round_money(ensure_non_negative(subtotal, "subtotal"))
    if coupon is None:
        return CouponDiscountResult(
            applied=False,
            coupon_id=None,
            code=None,
            discount_amount=ZERO,
            reason="no_coupon",
        )

    if usage_count < 0:
        raise ValueError("usage_count cannot be negative.")

    if as_of is not None:
        if as_of < coupon.valid_from:
            return CouponDiscountResult(
                applied=False,
                coupon_id=coupon.coupon_id,
                code=coupon.code,
                discount_amount=ZERO,
                reason="coupon_not_yet_valid",
            )
        if as_of > coupon.valid_to:
            return CouponDiscountResult(
                applied=False,
                coupon_id=coupon.coupon_id,
                code=coupon.code,
                discount_amount=ZERO,
                reason="coupon_expired",
            )

    if coupon.usage_limit is not None and usage_count >= coupon.usage_limit:
        return CouponDiscountResult(
            applied=False,
            coupon_id=coupon.coupon_id,
            code=coupon.code,
            discount_amount=ZERO,
            reason="usage_limit_reached",
        )

    if min_booking_amount is not None:
        min_required = round_money(ensure_non_negative(min_booking_amount, "min_booking_amount"))
        if clean_subtotal < min_required:
            return CouponDiscountResult(
                applied=False,
                coupon_id=coupon.coupon_id,
                code=coupon.code,
                discount_amount=ZERO,
                reason="below_min_booking_amount",
            )

    discount_type = coupon.discount_type.strip().lower()
    if discount_type not in VALID_DISCOUNT_TYPES:
        raise ValueError(
            f"Unsupported discount_type: {coupon.discount_type!r}. "
            f"Expected one of {sorted(VALID_DISCOUNT_TYPES)}."
        )

    value = ensure_non_negative(coupon.value, "coupon.value")
    if discount_type == "flat":
        raw_discount = value
    else:
        if value > Decimal("100"):
            raise ValueError("Percentage coupon value cannot exceed 100.")
        raw_discount = clean_subtotal * (value / Decimal("100"))

    discount_amount = round_money(raw_discount)
    if max_discount_amount is not None:
        cap = round_money(ensure_non_negative(max_discount_amount, "max_discount_amount"))
        discount_amount = min(discount_amount, cap)

    discount_amount = min(discount_amount, clean_subtotal)
    return CouponDiscountResult(
        applied=True,
        coupon_id=coupon.coupon_id,
        code=coupon.code,
        discount_amount=discount_amount,
    )


def calculate_fare(
    pricing_rule: PricingRuleInput,
    *,
    fare_type: str = DEFAULT_FARE_TYPE,
    duration_hours: Decimal | int | float | str = Decimal("0"),
    distance_km: Decimal | int | float | str = Decimal("0"),
    day_hours: Decimal | int | float | str = DEFAULT_DAY_HOURS,
    waiting_minutes: int = 0,
    free_waiting_minutes: int = 0,
    waiting_fare_paused: bool = False,
    paused_waiting_minutes: int = 0,
    is_night: Optional[bool] = None,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
    apply_return_allowance: bool = False,
    toll_amount: Decimal | int | float | str = ZERO,
    other_amount: Decimal | int | float | str = ZERO,
    min_zone_fare: Decimal | int | float | str = ZERO,
    tax_rate: Decimal | int | float | str = ZERO,
    coupon: Optional[CouponInput] = None,
    coupon_usage_count: int = 0,
    coupon_min_booking_amount: Optional[Decimal | int | float | str] = None,
    coupon_max_discount_amount: Optional[Decimal | int | float | str] = None,
    as_of: Optional[datetime] = None,
    night_start: time = DEFAULT_NIGHT_START,
    night_end: time = DEFAULT_NIGHT_END,
) -> FareBreakdown:
    """Calculate an itemised fare matching FARE_LINE_ITEM rows.

    Defaults follow Nihar's Phase 3/10 drafts and Tarun's worker inputs:
    - ``fare_type``: ``"hourly"`` (default), ``"per_km"``, ``"day"``, or ``"return_trip"``
    - ``waiting_charge`` is treated as **per hour** (converted from billable minutes / 60).
    - ``waiting_minutes`` minus ``free_waiting_minutes`` and ``paused_waiting_minutes`` is
      clamped at 0; ``waiting_fare_paused=True`` waives all waiting charges.
    - ``night_charge`` is a flat charge per trip when night window applies.
    - ``apply_return_allowance=True`` adds ``pricing_rule.return_allowance``.
    - ``tax_rate`` defaults to ``0.00`` until Rasid confirms GST rate and order.
    - ``SERVICE_ZONE.min_fare`` is enforced on the pre-discount, pre-tax subtotal.
    """
    normalized_type = fare_type.strip().lower()
    if normalized_type not in VALID_FARE_TYPES:
        raise ValueError(f"fare_type must be one of {sorted(VALID_FARE_TYPES)}.")

    hourly_rate = ensure_non_negative(pricing_rule.hourly_rate, "hourly_rate")
    km_rate = ensure_non_negative(pricing_rule.km_rate, "km_rate")
    night_charge = ensure_non_negative(pricing_rule.night_charge, "night_charge")
    waiting_charge = ensure_non_negative(pricing_rule.waiting_charge, "waiting_charge")
    return_allowance = ensure_non_negative(pricing_rule.return_allowance, "return_allowance")
    min_hours = ensure_non_negative(pricing_rule.min_hours, "min_hours")

    hours = ensure_non_negative(duration_hours, "duration_hours")
    distance = ensure_non_negative(distance_km, "distance_km")
    default_day_hrs = ensure_non_negative(day_hours, "day_hours")
    toll = round_money(ensure_non_negative(toll_amount, "toll_amount"))
    other = round_money(ensure_non_negative(other_amount, "other_amount"))
    zone_min = round_money(ensure_non_negative(min_zone_fare, "min_zone_fare"))
    rate = ensure_rate(tax_rate, "tax_rate")

    if waiting_minutes < 0:
        raise ValueError("waiting_minutes cannot be negative.")
    if free_waiting_minutes < 0:
        raise ValueError("free_waiting_minutes cannot be negative.")
    if paused_waiting_minutes < 0:
        raise ValueError("paused_waiting_minutes cannot be negative.")

    billable_hours = Decimal("0")
    base_item_type = "base"
    base_amount = ZERO
    km_amount = ZERO

    if normalized_type == "hourly":
        billable_hours = max(hours, min_hours)
        base_item_type = "hourly"
        base_amount = round_money(billable_hours * hourly_rate)
    elif normalized_type == "per_km":
        km_amount = round_money(distance * km_rate)
    elif normalized_type == "day":
        # Default rule until Rasid confirms day-package pricing.
        billable_hours = max(hours, min_hours, default_day_hrs)
        base_item_type = "base"
        base_amount = round_money(billable_hours * hourly_rate)
    elif normalized_type == "return_trip":
        # Default rule until Rasid confirms return-trip pricing.
        billable_hours = max(hours, min_hours)
        base_item_type = "base"
        base_amount = round_money(billable_hours * hourly_rate)
        km_amount = round_money(distance * km_rate)

    if waiting_fare_paused:
        billable_waiting_minutes = 0
    else:
        billable_waiting_minutes = max(
            waiting_minutes - free_waiting_minutes - paused_waiting_minutes,
            0,
        )
    waiting_amount = round_money(
        (to_decimal(billable_waiting_minutes) / Decimal("60")) * waiting_charge
    )

    apply_night = (
        is_night
        if is_night is not None
        else trip_overlaps_night(start_time, end_time, night_start, night_end)
    )
    night_amount = round_money(night_charge) if apply_night else ZERO
    return_amount = round_money(return_allowance) if apply_return_allowance else ZERO

    raw_subtotal = round_money(
        base_amount
        + km_amount
        + waiting_amount
        + night_amount
        + return_amount
        + toll
        + other
    )
    min_fare_applied = raw_subtotal < zone_min
    subtotal = zone_min if min_fare_applied else raw_subtotal

    coupon_result = calculate_coupon_discount(
        subtotal,
        coupon,
        usage_count=coupon_usage_count,
        as_of=as_of,
        min_booking_amount=coupon_min_booking_amount,
        max_discount_amount=coupon_max_discount_amount,
    )
    discount_amount = coupon_result.discount_amount

    taxable_amount = round_money(subtotal - discount_amount)
    tax_amount = round_money(taxable_amount * rate)
    total_fare = round_money(taxable_amount + tax_amount)

    line_items: list[FareLineItem] = []
    if base_amount > ZERO:
        line_items.append(
            FareLineItem(
                item_type=base_item_type,
                description=f"{normalized_type.capitalize()} charge ({billable_hours} hr x {round_money(hourly_rate)})",
                amount=base_amount,
            )
        )
    if km_amount > ZERO:
        line_items.append(
            FareLineItem(
                item_type="km",
                description=f"Distance charge ({distance} km x {round_money(km_rate)})",
                amount=km_amount,
            )
        )
    if waiting_amount > ZERO:
        line_items.append(
            FareLineItem(
                item_type="waiting",
                description=f"Waiting charge ({billable_waiting_minutes} min @ {round_money(waiting_charge)}/hr)",
                amount=waiting_amount,
            )
        )
    if night_amount > ZERO:
        line_items.append(
            FareLineItem(
                item_type="night",
                description="Night charge (flat per trip)",
                amount=night_amount,
            )
        )
    if return_amount > ZERO:
        line_items.append(
            FareLineItem(
                item_type="return",
                description="Return allowance",
                amount=return_amount,
            )
        )
    if toll > ZERO:
        line_items.append(
            FareLineItem(
                item_type="toll",
                description="Toll charge",
                amount=toll,
            )
        )
    if other > ZERO:
        line_items.append(
            FareLineItem(
                item_type="other",
                description="Other charge",
                amount=other,
            )
        )
    if min_fare_applied:
        top_up = round_money(zone_min - raw_subtotal)
        line_items.append(
            FareLineItem(
                item_type="base",
                description=f"Minimum zone fare adjustment ({zone_min})",
                amount=top_up,
            )
        )
    if discount_amount > ZERO and coupon is not None:
        line_items.append(
            FareLineItem(
                item_type="discount",
                description=f"Coupon discount ({coupon.code})",
                amount=-discount_amount,
            )
        )
    if tax_amount > ZERO:
        line_items.append(
            FareLineItem(
                item_type="tax",
                description=f"Tax ({round_money(rate * Decimal('100'))}%)",
                amount=tax_amount,
            )
        )

    return FareBreakdown(
        fare_type=normalized_type,
        rule_id=pricing_rule.rule_id,
        base_amount=base_amount,
        km_amount=km_amount,
        waiting_amount=waiting_amount,
        night_amount=night_amount,
        return_amount=return_amount,
        toll_amount=toll,
        other_amount=other,
        subtotal=subtotal,
        discount_amount=discount_amount,
        taxable_amount=taxable_amount,
        tax_amount=tax_amount,
        total_fare=total_fare,
        min_fare_applied=min_fare_applied,
        line_items=tuple(line_items),
    )
