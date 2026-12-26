# `backend/logic` — Business-Logic Functions

Owner: **Soumya Ranjan Panda**  
Branch: `backend/soumya` → PR to `team/backend` (reviewer: **Rasid**)

Pure Python modules (no FastAPI, SQLAlchemy, Redis, or dispatch code). All names follow ER Diagram v2 (77 tables, 11 phases).

## Modules

| File | Purpose | ER Tables Referenced |
| --- | --- | --- |
| [`fare.py`](fare.py) | Hourly, per-km, and combined fare calculation; night, waiting (with Breakdown Assist pause), return allowance, min zone fare, tax, coupon validation, and itemised line items | `PRICING_RULE`, `SERVICE_ZONE`, `BOOKING`, `TRIP`, `BREAKDOWN_ASSIST`, `FARE_LINE_ITEM`, `COUPON`, `COUPON_USE` |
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

## Open Items to Confirm with Team

- **Nihar (Database lead):**
  - Final enum values for `COUPON.discount_type`, `CANCELLATION_POLICY.applies_to`, `DRIVER_DOCUMENT.verify_status`, `TRUST_SCORE.flag_status`, and `FARE_LINE_ITEM.item_type` (`base`, `km`, `waiting`, `night`, `return`, `tax`, `discount`).
  - Whether `COUPON` needs `min_order_amount` / `max_discount_amount` columns (not in ER v2 — not added here).
  - Where Duty Guard quiz answer keys and passing thresholds are stored (`LESSON` has `lesson_id`, `badge_id`, `title`, `language`, `content_url`, while `LESSON_PROGRESS` stores `quiz_score` and `passed`).
- **Rasid (Backend lead):**
  - Exact GST/tax rate and whether platform commission is calculated before or after tax.
  - Default night-charge window (currently configurable, default `22:00`–`06:00`).
  - Default trust-score weights and flag thresholds (`normal` / `watch` / `flagged` / `critical`).
- **Tarun (Backend developer):**
  - Confirm `waiting_fare_paused` / `paused_waiting_minutes` inputs from `BREAKDOWN_ASSIST` and exact `required_doc_types` list for onboarding.
  - Confirm Duty Guard pass score default (currently `80.00`).
