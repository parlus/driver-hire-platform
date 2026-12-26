"""Pure Python business-logic functions for the Driver-Hire Platform.

Owner: Soumya Ranjan Panda (branch: backend/soumya, team branch: team/backend).
No API, database, Redis, or dispatch code lives in this package.
"""

from .cancellation import (
    CancellationPolicyInput,
    CancellationResult,
    calculate_cancellation_and_refund,
    calculate_cancellation_fee,
    calculate_refund_amount,
    select_active_policy,
)
from .documents import (
    DocumentExpiryReport,
    DocumentInput,
    ExpiryCheckResult,
    check_driver_documents,
    check_expiry_status,
    check_vehicle_documents,
    should_send_reminder,
)
from .duty_guard import (
    DEFAULT_PASS_SCORE,
    BadgeAwardDecision,
    LessonProgressInput,
    QuizScoreResult,
    check_badge_eligibility,
    evaluate_badge_awards,
    score_quiz,
)
from .fare import (
    CouponDiscountResult,
    CouponInput,
    FareBreakdown,
    FareLineItem,
    PricingRuleInput,
    calculate_coupon_discount,
    calculate_fare,
    is_night_time,
    trip_overlaps_night,
)
from .payments import (
    PaymentSplit,
    PayoutSummary,
    calculate_payment_split,
    calculate_payout_summary,
)
from .ratings import (
    RatingSummary,
    calculate_rating_average,
    calculate_rating_summary,
    update_rating_average,
    validate_stars,
)
from .trust_score import (
    TrustScoreResult,
    TrustScoreSignals,
    TrustScoreWeights,
    calculate_trust_score,
    determine_flag_status,
)

__all__ = [
    # Fare & Coupons
    "PricingRuleInput",
    "CouponInput",
    "FareLineItem",
    "CouponDiscountResult",
    "FareBreakdown",
    "is_night_time",
    "trip_overlaps_night",
    "calculate_coupon_discount",
    "calculate_fare",
    # Cancellation & Refund
    "CancellationPolicyInput",
    "CancellationResult",
    "select_active_policy",
    "calculate_cancellation_fee",
    "calculate_refund_amount",
    "calculate_cancellation_and_refund",
    # Payments & Payouts
    "PaymentSplit",
    "PayoutSummary",
    "calculate_payment_split",
    "calculate_payout_summary",
    # Trust Score
    "TrustScoreSignals",
    "TrustScoreWeights",
    "TrustScoreResult",
    "determine_flag_status",
    "calculate_trust_score",
    # Ratings
    "RatingSummary",
    "validate_stars",
    "calculate_rating_average",
    "update_rating_average",
    "calculate_rating_summary",
    # Documents
    "DocumentInput",
    "ExpiryCheckResult",
    "DocumentExpiryReport",
    "check_expiry_status",
    "should_send_reminder",
    "check_driver_documents",
    "check_vehicle_documents",
    # Duty Guard
    "DEFAULT_PASS_SCORE",
    "LessonProgressInput",
    "QuizScoreResult",
    "BadgeAwardDecision",
    "score_quiz",
    "check_badge_eligibility",
    "evaluate_badge_awards",
]
