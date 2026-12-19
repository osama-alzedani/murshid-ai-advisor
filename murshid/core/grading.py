"""Grade arithmetic on the Saudi 5-point scale.

LLMs are unreliable at arithmetic, so the agent never computes a GPA itself:
it calls tools backed by these functions.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from ..config import POLICY, Policy

LETTERS = ["A+", "A", "B+", "B", "C+", "C", "D+", "D", "F"]


@dataclass(frozen=True)
class Attempt:
    course: str
    term: str
    credits: int
    grade: str | None          # None while the course is in progress
    status: str = "completed"  # completed | in_progress | withdrawn

    @property
    def graded(self) -> bool:
        return self.status == "completed" and self.grade is not None


def normalize_grade(grade: str) -> str:
    g = grade.strip().upper().replace(" ", "")
    if g not in LETTERS:
        raise ValueError(f"'{grade}' is not a valid grade; use one of {', '.join(LETTERS)}")
    return g


def points(grade: str, policy: Policy = POLICY) -> float:
    return policy.grade_points[normalize_grade(grade)]


def letter_from_score(score: float, policy: Policy = POLICY) -> str:
    for letter in LETTERS:
        if score >= policy.grade_floors[letter]:
            return letter
    return "F"


def letter_from_points(value: float, policy: Policy = POLICY) -> str:
    """Nearest letter at or above a grade-point value (e.g. 3.2 -> 'C+')."""
    for letter in reversed(LETTERS):
        if policy.grade_points[letter] >= value - 1e-9:
            return letter
    return "A+"


def passed(grade: str | None, policy: Policy = POLICY) -> bool:
    return grade is not None and normalize_grade(grade) != "F"


def counted_attempts(attempts: Iterable[Attempt], policy: Policy = POLICY) -> list[Attempt]:
    """Graded attempts that enter the GPA under the repeat policy."""
    graded = [a for a in attempts if a.graded]
    if policy.repeat_policy == "latest_attempt":
        latest: dict[str, Attempt] = {}
        for a in graded:  # attempts arrive in chronological order
            latest[a.course] = a
        return list(latest.values())
    return graded


def gpa(attempts: Iterable[Attempt], policy: Policy = POLICY) -> tuple[float, int, float]:
    """Return (quality points, attempted credits, GPA) for the counted attempts."""
    counted = counted_attempts(attempts, policy)
    qp = sum(a.credits * points(a.grade, policy) for a in counted)
    cr = sum(a.credits for a in counted)
    return qp, cr, (qp / cr if cr else 0.0)


def rating(cgpa: float, policy: Policy = POLICY) -> str:
    for floor, name in policy.rating_bands:
        if cgpa >= floor - 1e-9:
            return name
    return f"Below {policy.warning_threshold:.2f}"


def honours(cgpa: float, has_failure: bool, policy: Policy = POLICY) -> str | None:
    if has_failure:
        return None
    if cgpa >= policy.first_honours:
        return "First Class Honours"
    if cgpa >= policy.second_honours:
        return "Second Class Honours"
    return None


def round2(x: float) -> float:
    """Round half up to 2 decimals (avoids banker's rounding surprises)."""
    return float(f"{x + 1e-9:.2f}")
