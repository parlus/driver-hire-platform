"""Unit tests for backend.logic.duty_guard."""

from datetime import date
from decimal import Decimal
import pytest

from backend.logic.duty_guard import (
    LessonProgressInput,
    check_badge_eligibility,
    evaluate_badge_awards,
    score_quiz,
)


def test_score_quiz_mapping_and_sequence() -> None:
    res = score_quiz(
        submitted_answers={"q1": "A", "q2": " b ", "q3": "c", "q4": "d", "q5": "x"},
        answer_key={"q1": "a", "q2": "B", "q3": "C", "q4": "D", "q5": "E"},
        pass_score=80,
    )
    assert res.correct_count == 4
    assert res.total_questions == 5
    assert res.score == Decimal("80.00")
    assert res.passed is True

    seq_fail = score_quiz(["a", "x", "c", "d"], ["a", "b", "c", "d"], pass_score=80)
    assert seq_fail.score == Decimal("75.00")
    assert seq_fail.passed is False


def test_score_quiz_validation_errors() -> None:
    with pytest.raises(ValueError, match="empty"):
        score_quiz({}, {})
    with pytest.raises(ValueError, match="length"):
        score_quiz(["a"], ["a", "b"])
    with pytest.raises(ValueError, match="pass_score"):
        score_quiz(["a"], ["a"], pass_score=105)


def test_check_badge_eligibility_and_evaluate_awards() -> None:
    earned_date = date(2026, 12, 26)
    progress = [
        LessonProgressInput("drv-1", "les-1", Decimal("90.00"), True),
        LessonProgressInput("drv-1", "les-2", Decimal("85.00"), True),
        LessonProgressInput("drv-1", "les-3", Decimal("60.00"), False),
        LessonProgressInput("drv-2", "les-3", Decimal("100.00"), True),
    ]

    eligible = check_badge_eligibility(
        "drv-1",
        "badge-safe",
        ["les-1", "les-2"],
        progress,
        as_of=earned_date,
    )
    assert eligible.should_award is True
    assert eligible.reason == "eligible"
    assert eligible.earned_on == earned_date

    already = check_badge_eligibility(
        "drv-1",
        "badge-safe",
        ["les-1", "les-2"],
        progress,
        existing_badge_ids=["badge-safe"],
    )
    assert already.should_award is False
    assert already.reason == "already_earned"

    incomplete = check_badge_eligibility("drv-1", "badge-night", ["les-3"], progress)
    assert incomplete.should_award is False
    assert incomplete.missing_lesson_ids == ("les-3",)

    newly_awarded = evaluate_badge_awards(
        "drv-1",
        {
            "badge-safe": ["les-1", "les-2"],
            "badge-old": ["les-1"],
            "badge-night": ["les-3"],
            "badge-empty": [],
        },
        progress,
        existing_badge_ids=["badge-old"],
        as_of=earned_date,
    )
    assert [d.badge_id for d in newly_awarded] == ["badge-safe"]
