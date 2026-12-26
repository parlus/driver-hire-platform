"""Shared Decimal helpers for exact currency and percentage math.

Per docs/database.md (Nihar): all money columns use NUMERIC(12, 2)
(up to 9,999,999,999.99). Always use Decimal, never float.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

MONEY_QUANT = Decimal("0.01")
ZERO = Decimal("0.00")
MAX_NUMERIC_12_2 = Decimal("9999999999.99")


def to_decimal(value: Decimal | int | float | str, field_name: str = "value") -> Decimal:
    """Convert a numeric input safely to Decimal (using str for floats)."""
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be a number, not bool.")
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, int):
        result = Decimal(value)
    elif isinstance(value, (float, str)):
        try:
            result = Decimal(str(value))
        except InvalidOperation as exc:
            raise ValueError(f"{field_name} must be a valid decimal number.") from exc
    else:
        raise ValueError(f"{field_name} must be a valid decimal number.")

    if not result.is_finite():
        raise ValueError(f"{field_name} must be a finite number.")
    return result


def round_money(value: Decimal | int | float | str) -> Decimal:
    """Round a monetary amount to 2 decimal places matching NUMERIC(12, 2)."""
    rounded = to_decimal(value, "amount").quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    if abs(rounded) > MAX_NUMERIC_12_2:
        raise ValueError("amount exceeds NUMERIC(12, 2) limit (9999999999.99).")
    return rounded


def ensure_non_negative(
    value: Decimal | int | float | str,
    field_name: str,
) -> Decimal:
    """Validate that a numeric input is >= 0 and return it as Decimal."""
    dec = to_decimal(value, field_name)
    if dec < Decimal("0"):
        raise ValueError(f"{field_name} cannot be negative.")
    return dec


def ensure_rate(
    value: Decimal | int | float | str,
    field_name: str,
) -> Decimal:
    """Validate that a fractional rate is between 0 and 1 inclusive (e.g. 0.18 for 18%)."""
    dec = to_decimal(value, field_name)
    if dec < Decimal("0") or dec > Decimal("1"):
        raise ValueError(f"{field_name} must be between 0 and 1.")
    return dec
