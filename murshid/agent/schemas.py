"""Pydantic argument schemas for every tool.

The same schemas are handed to the LLM (as JSON Schema, via LangChain) and used to
validate the arguments the LLM sends back before anything is executed (Module 2:
parsing and validating tool calls).
"""
from __future__ import annotations

import re
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

Grade = Literal["A+", "A", "B+", "B", "C+", "C", "D+", "D", "F"]
ChartKind = Literal["gpa_trend", "grade_distribution", "degree_progress", "graduation_roadmap", "course_outcomes"]
Day = Literal["Sun", "Mon", "Tue", "Wed", "Thu"]
CODE_RE = re.compile(r"^[A-Z]{2,4} \d{3}$")


def _code(v: str) -> str:
    raw = v.strip().upper().replace("-", " ").replace("_", " ")
    letters = "".join(ch for ch in raw if ch.isalpha())
    digits = "".join(ch for ch in raw if ch.isdigit())
    code = f"{letters} {digits}"
    if not CODE_RE.match(code):
        raise ValueError(f"'{v}' is not a course code like 'CS 211'")
    return code


class Strict(BaseModel):
    """Base for tool arguments. Unknown keys are rejected by the manual loop's own check
    (see manual_loop.validate_call) rather than via additionalProperties, which some
    providers' function-calling schemas do not accept."""
    model_config = ConfigDict(extra="ignore")


class NoArgs(Strict):
    pass


class TranscriptArgs(Strict):
    term: Optional[str] = Field(None, description="Hijri term code such as '1447-2'. Omit for all terms.")

    @field_validator("term")
    @classmethod
    def _term(cls, v):
        if v is not None and not re.match(r"^14\d\d-[12]$", v.strip()):
            raise ValueError("term must look like '1447-2' (Hijri year, then 1 or 2)")
        return v.strip() if v else v


class CourseArgs(Strict):
    course_code: str = Field(description="Course code, e.g. 'CS 211'.")

    @field_validator("course_code")
    @classmethod
    def normalize_code(cls, v):
        return _code(v)


class GradeChoice(Strict):
    course_code: str = Field(description="An in-progress course code, e.g. 'CS 211'.")
    grade: Grade = Field(description="Expected letter grade.")

    @field_validator("course_code")
    @classmethod
    def normalize_code(cls, v):
        return _code(v)

    @field_validator("grade", mode="before")
    @classmethod
    def upper_grade(cls, v):
        return v.strip().upper() if isinstance(v, str) else v


class SimulateArgs(Strict):
    grades: list[GradeChoice] = Field(default_factory=list,
                                      description="Expected grade for specific in-progress courses.")
    default_grade: Optional[Grade] = Field(
        None, description="Grade assumed for every in-progress course not listed ('the rest').")


class TargetArgs(Strict):
    target_cgpa: float = Field(ge=1.0, le=5.0, description="Target cumulative GPA on the 5.00 scale.")


class GraduationArgs(Strict):
    assume_failed_courses: list[str] = Field(
        default_factory=list, description="In-progress courses to assume failed, for 'what if I fail X' questions.")

    @field_validator("assume_failed_courses")
    @classmethod
    def _codes(cls, v):
        return [_code(c) for c in v]


class PlanArgs(Strict):
    max_credits: Optional[int] = Field(None, ge=3, le=21, description="Upper limit on credit hours.")
    avoid_days: list[Day] = Field(default_factory=list, description="Days the student cannot attend.")


class PolicyArgs(Strict):
    question: str = Field(description="The policy question in the student's words.")


class ChartArgs(Strict):
    chart: ChartKind = Field(description="Which chart to draw.")
    course_code: Optional[str] = Field(None, description="Required only for course_outcomes.")

    @field_validator("course_code")
    @classmethod
    def _c(cls, v):
        return _code(v) if v else v


class SQLArgs(Strict):
    question: str = Field(description="A question about the catalogue, sections or anonymised course outcomes.")
