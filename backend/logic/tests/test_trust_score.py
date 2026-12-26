"""Unit tests for backend.logic.trust_score."""

from datetime import datetime, timezone
from decimal import Decimal
import pytest

from backend.logic.trust_score import (
    TrustScoreSignals,
    calculate_trust_score,
    determine_flag_status,
)


def test_determine_flag_status_bands() -> None:
    assert determine_flag_status(85) == "normal"
    assert determine_flag_status(70) == "normal"
    assert determine_flag_status(69.99) == "watch"
    assert determine_flag_status(50) == "watch"
    assert determine_flag_status(49.99) == "flagged"
    assert determine_flag_status(30) == "flagged"
    assert determine_flag_status(29.99) == "critical"


def test_calculate_trust_score_high_performer_clamped_to_100() -> None:
    now = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
    result = calculate_trust_score(
        TrustScoreSignals(
            rating_avg=Decimal("5.0"),
            completed_trips=50,
            badge_count=5,
        ),
        as_of=now,
    )
    assert result.score == Decimal("100.00")
    assert result.flag_status == "normal"
    assert result.last_calculated_at == now
    assert result.breakdown["trip_completion_bonus"] == Decimal("10.00")
    assert result.breakdown["badge_bonus"] == Decimal("6.00")


def test_calculate_trust_score_penalties_and_floor_zero() -> None:
    res = calculate_trust_score(
        TrustScoreSignals(
            rating_avg=Decimal("3.0"),  # -10
            cancelled_assignments=2,  # -6
            expired_docs_count=1,  # -12
            complaint_count=1,  # -10
            safety_alert_count=1,  # -8
        )
    )
    # 75 - 10 - 6 - 12 - 10 - 8 = 29
    assert res.score == Decimal("29.00")
    assert res.flag_status == "critical"

    floor_res = calculate_trust_score(
        TrustScoreSignals(
            rating_avg=Decimal("1.0"),
            rejected_docs_count=3,
            suspension_count=4,
        )
    )
    assert floor_res.score == Decimal("0.00")
    assert floor_res.flag_status == "critical"


def test_calculate_trust_score_validation_errors() -> None:
    with pytest.raises(ValueError, match="rating_avg"):
        calculate_trust_score(TrustScoreSignals(rating_avg=Decimal("6.0")))
    with pytest.raises(ValueError, match="complaint_count"):
        calculate_trust_score(TrustScoreSignals(complaint_count=-1))
    with pytest.raises(ValueError, match="score"):
        determine_flag_status(101)
