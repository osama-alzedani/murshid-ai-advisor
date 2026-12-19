"""Module 1-2: LCEL chains.

advising_note_chain  RunnableParallel gathers two tool results at once, then
                     prompt | model | StrOutputParser writes the note.
recommendation_chain prompt | model.with_structured_output(Recommendation)
                     returns a validated Pydantic object instead of free text.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from .prompts import NOTE_HUMAN, NOTE_SYSTEM
from .session import set_student
from .toolkit import execute


class Recommendation(BaseModel):
    """A structured advising recommendation (structured output)."""
    headline: str = Field(description="One-sentence summary of the student's situation.")
    risk_level: Literal["low", "medium", "high"] = Field(description="Academic risk this term.")
    priorities: list[str] = Field(description="Two or three priorities, most important first.")
    courses_next_term: list[str] = Field(description="Course codes recommended for next term.")
    refer_to_human_advisor: bool = Field(description="True if a human advisor should follow up.")


def _tool_json(name: str):
    def run(sid: str) -> str:
        set_student(sid)
        return execute(name).content
    return run


def gather():
    from langchain_core.runnables import RunnableLambda, RunnableParallel

    return RunnableParallel(profile=RunnableLambda(_tool_json("get_student_profile")),
                            plan=RunnableLambda(_tool_json("build_semester_plan")))


def advising_note_chain(model):
    from langchain_core.output_parsers import StrOutputParser
    from langchain_core.prompts import ChatPromptTemplate

    prompt = ChatPromptTemplate.from_messages([("system", NOTE_SYSTEM), ("human", NOTE_HUMAN)])
    return gather() | prompt | model | StrOutputParser()


def recommendation_chain(model):
    from langchain_core.prompts import ChatPromptTemplate

    prompt = ChatPromptTemplate.from_messages([
        ("system", "You are an academic advisor. Use only the facts given."),
        ("human", "Profile: {profile}\nPlan: {plan}\nProduce a structured recommendation.")])
    return gather() | prompt | model.with_structured_output(Recommendation)


def offline_note(sid: str) -> str:
    """Template fallback used when no LLM is configured."""
    set_student(sid)
    p = execute("get_student_profile").data
    plan = execute("build_semester_plan").data
    first = p["name"].split()[0]
    items = []
    if p["outstanding_failed_courses"]:
        items.append(f"Make {', '.join(p['outstanding_failed_courses'])} your first priority this term; "
                     "book tutoring early.")
    if p["standing"]["on_warning"]:
        items.append("Meet your advisor this week to agree a recovery plan for the warning.")
    items.append(f"Register the proposed {plan['total_credits']}-credit plan for next term: "
                 f"{', '.join(c['code'] for c in plan['courses'])}.")
    items.append("Check your progress with Murshid after the midterm exams.")
    body = "\n".join(f"{i}. {t}" for i, t in enumerate(items[:3], 1))
    return (f"Dear {first},\n\nYour cumulative GPA is {p['cgpa']:.2f} / 5.00 ({p['standing']['status'].lower()}) "
            f"with {p['earned_credits']} of {p['required_credits']} credits earned. Here is what to do next:\n\n"
            f"{body}\n\nYour advisor, {p['advisor']}")
