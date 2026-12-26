# `backend/logic` — Business-Logic Functions

Owner: **Soumya Ranjan Panda**  
Branch: `backend/soumya` → PR to `team/backend` (reviewer: **Rasid**)

Pure Python modules (no FastAPI, SQLAlchemy, Redis, or dispatch code). All names follow ER Diagram v2 (77 tables, 11 phases) and Nihar's Phase 3 & 10 draft conventions (`NUMERIC(12, 2)` via `Decimal`).

## Modules

| File | Purpose | ER Tables Referenced |
| --- | --- | --- |
| [`fare.py`](fare.py) | `hourly` (default), `per_km`, `day`, `return_trip` fare calculation; per-hour waiting (with `free_waiting_minutes`, `paused_waiting_minutes`, and `waiting_fare_paused`), flat night charge, `apply_return_allowance`, `toll`, `other`, min zone fare, tax, coupon validation (`percent`, `flat`), and itemised line items (negative allowed for `discount`) | `PRICING_RULE`, `SERVICE_ZONE`, `BOOKING`, `TRIP`, `BREAKDOWN_ASSIST`, `FARE_LINE_ITEM`, `COUPON`, `COUPON_USE` |
| [`cancellation.py`](cancellation.py) | Active cancellation policy lookup, cancellation fee (free window + cap), and refund amount | `CANCELLATION_POLICY`, `BOOKING`, `PAYMENT`, `REFUND` |
| [`payments.py`](payments.py) | Commission vs. driver earning split and payout eligibility summary | `PAYMENT`, `PAYOUT` |
| [`trust_score.py`](trust_score.py) | 0–100 driver trust score and flag status calculation with breakdown | `TRUST_SCORE`, `DRIVER_PROFILE`, `DRIVER_DOCUMENT`, `VERIFICATION_CHECK`, `DRIVER_BADGE`, `TRIP`, `DRIVER_ASSIGNMENT`, `ALERT`, `COMPLAINT`, `SUSPENSION` |
| [`ratings.py`](ratings.py) | Star rating validation, average, incremental update, and 1–5 star distribution | `RATING`, `DRIVER_PROFILE` |
| [`documents.py`](documents.py) | Expiry status checks, reminder cooldown, driver document batch check, and vehicle expiry checks | `DRIVER_DOCUMENT`, `DOCUMENT_REMINDER`, `VERIFICATION_CHECK`, `VEHICLE` |
| [`duty_guard.py`](duty_guard.py) | Duty Guard quiz scoring and badge-award eligibility rules | `BADGE`, `DRIVER_BADGE`, `LESSON`, `LESSON_PROGRESS` |

## Run Tests (Windows PowerShell)

```powershell
$env:PYTHONPATH = "."
pytest backend/logic/tests -v
```

## Confirmed with Team

- **Nihar (Database lead):**
  - `BOOKING.fare_type`: `hourly`, `per_km`, `day`, `return_trip` (default `hourly`; no `combined`).
  - `FARE_LINE_ITEM.item_type`: `base`, `km`, `hourly`, `waiting`, `night`, `return`, `tax`, `discount`, `toll`, `other`.
  - `COUPON.discount_type`: `percent`, `flat` (default `flat`).
  - `FARE_LINE_ITEM.amount`: negative values allowed for `discount` (`SUM(amount) == total_fare`); money precision is `NUMERIC(12, 2)`.
  - Draft units: `waiting_charge` per hour (₹50/hr seed), `night_charge` flat per trip (₹100 seed).
  - Missing columns (`tax_rate`, night hours, `free_waiting_minutes`, coupon min/max) are kept as config/input parameters.
- **Tarun (Backend dev):**
  - `paused_waiting_minutes: int = 0` clamped so billable waiting minutes never goes below `0`.
  - `apply_return_allowance: bool = False`.

## Defaults Pending Final Sign-Off

- **Rasid (Backend lead):**
  - Confirm `waiting_charge` (per hour) and `night_charge` (flat per trip) units, `day` (`day_hours=8`) and `return_trip` formulas.
  - Confirm GST/tax rate (default `0.00`), commission before vs. after tax, negative discount API convention, and night window (default `22:00`–`06:00`).
  - Confirm whether `return_allowance` applies only to completed trips and when breakdown waiting pause starts.
  - Confirm trust-score weights and flag thresholds (`normal` / `watch` / `flagged` / `critical`).
- **Nihar (Database lead):**
  - Confirm remaining enums (`CANCELLATION_POLICY.applies_to`, `DRIVER_DOCUMENT.verify_status`, `TRUST_SCORE.flag_status`) and where Duty Guard quiz answer keys / pass thresholds are stored.
- **Bhaskar (Testing lead):**
  - Confirm keeping Soumya's unit tests in `backend/logic/tests/`.
