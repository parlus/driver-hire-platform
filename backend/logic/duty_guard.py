"""Duty Guard quiz scoring and badge-award rules.

ER Diagram v2 references (read-only contract):
- BADGE (Phase 2): badge_id, name, description
- DRIVER_BADGE (Phase 2): driver_id, badge_id, earned_on
- LESSON (Phase 2): lesson_id, badge_id, title, language, content_url
- LESSON_PROGRESS (Phase 2): progress_id, driver_id, lesson_id, quiz_score, passed, completed_at
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Iterable, Mapping, Optional, Sequence

from ._money import round_money

DEFAULT_PASS_SCORE = Decimal("80.00")


@dataclass(frozen=True)
class LessonProgressInput:
    """Fields mirrored from LESSON_PROGRESS (Phase 2)."""

    driver_id: str
    lesson_id: str
    quiz_score: Decimal
    passed: bool


@dataclass(frozen=True)
class QuizScoreResult:
    """Result ready to save into LESSON_PROGRESS.quiz_score and passed."""

    score: Decimal
    correct_count: int
    total_questions: int
    passed: bool
    pass_score: Decimal


@dataclass(frozen=True)
class BadgeAwardDecision:
    """Decision indicating whether a driver should earn a DRIVER_BADGE row."""

    driver_id: str
    badge_id: str
    should_award: bool
    reason: str
    completed_lesson_ids: tuple[str, ...]
    missing_lesson_ids: tuple[str, ...]
    earned_on: Optional[date] = None


def _normalize_answer(answer: object) -> str:
    return str(answer).strip().casefold()


def score_quiz(
    submitted_answers: Mapping[str, object] | Sequence[object],
    answer_key: Mapping[str, object] | Sequence[object],
    *,
    pass_score: Decimal | int | float | str = DEFAULT_PASS_SCORE,
) -> QuizScoreResult:
    """Score a Duty Guard lesson quiz (supports dict question-id maps or sequences)."""
    threshold = round_money(pass_score)
    if threshold < Decimal("0") or threshold > Decimal("100"):
        raise ValueError("pass_score must be between 0 and 100.")

    if isinstance(answer_key, Mapping):
        if not isinstance(submitted_answers, Mapping):
            raise ValueError("submitted_answers must be a mapping when answer_key is a mapping.")
        if not answer_key:
            raise ValueError("answer_key cannot be empty.")
        total = len(answer_key)
        correct = sum(
            1
            for q_id, expected in answer_key.items()
            if q_id in submitted_answers
            and _normalize_answer(submitted_answers[q_id]) == _normalize_answer(expected)
        )
    else:
        if isinstance(submitted_answers, Mapping):
            raise ValueError("submitted_answers must be a sequence when answer_key is a sequence.")
        if not answer_key:
            raise ValueError("answer_key cannot be empty.")
        if len(submitted_answers) != len(answer_key):
            raise ValueError("submitted_answers length must match answer_key length.")
        total = len(answer_key)
        correct = sum(
            1
            for given, expected in zip(submitted_answers, answer_key)
            if _normalize_answer(given) == _normalize_answer(expected)
        )

    score = round_money((Decimal(correct) / Decimal(total)) * Decimal("100"))
    return QuizScoreResult(
        score=score,
        correct_count=correct,
        total_questions=total,
        passed=score >= threshold,
        pass_score=threshold,
    )


def check_badge_eligibility(
    driver_id: str,
    badge_id: str,
    required_lesson_ids: Iterable[str],
    lesson_progresses: Iterable[LessonProgressInput],
    *,
    existing_badge_ids: Iterable[str] = (),
    as_of: Optional[date] = None,
) -> BadgeAwardDecision:
    """Determine whether a driver has passed all required lessons for a BADGE."""
    required = list(dict.fromkeys(required_lesson_ids))
    if not required:
        return BadgeAwardDecision(
            driver_id=driver_id,
            badge_id=badge_id,
            should_award=False,
            reason="badge_has_no_lessons",
            completed_lesson_ids=(),
            missing_lesson_ids=(),
        )

    passed_lessons = {
        progress.lesson_id
        for progress in lesson_progresses
        if progress.driver_id == driver_id and progress.passed
    }
    completed = tuple(lesson_id for lesson_id in required if lesson_id in passed_lessons)
    missing = tuple(lesson_id for lesson_id in required if lesson_id not in passed_lessons)

    if badge_id in set(existing_badge_ids):
        return BadgeAwardDecision(
            driver_id=driver_id,
            badge_id=badge_id,
            should_award=False,
            reason="already_earned",
            completed_lesson_ids=completed,
            missing_lesson_ids=missing,
        )

    if missing:
        return BadgeAwardDecision(
            driver_id=driver_id,
            badge_id=badge_id,
            should_award=False,
            reason="incomplete_lessons",
            completed_lesson_ids=completed,
            missing_lesson_ids=missing,
        )

    return BadgeAwardDecision(
        driver_id=driver_id,
        badge_id=badge_id,
        should_award=True,
        reason="eligible",
        completed_lesson_ids=completed,
        missing_lesson_ids=(),
        earned_on=as_of or date.today(),
    )


def evaluate_badge_awards(
    driver_id: str,
    badge_lessons_map: Mapping[str, Iterable[str]],
    lesson_progresses: Iterable[LessonProgressInput],
    *,
    existing_badge_ids: Iterable[str] = (),
    as_of: Optional[date] = None,
) -> list[BadgeAwardDecision]:
    """Return BadgeAwardDecision objects for all newly earned badges only."""
    progress_list = list(lesson_progresses)
    existing_set = set(existing_badge_ids)
    awarded: list[BadgeAwardDecision] = []

    for badge_id, lesson_ids in badge_lessons_map.items():
        decision = check_badge_eligibility(
            driver_id=driver_id,
            badge_id=badge_id,
            required_lesson_ids=lesson_ids,
            lesson_progresses=progress_list,
            existing_badge_ids=existing_set,
            as_of=as_of,
        )
        if decision.should_award:
            awarded.append(decision)
    return awarded
