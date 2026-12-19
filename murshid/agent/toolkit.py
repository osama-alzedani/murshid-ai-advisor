"""Framework-agnostic tool implementations.

Each tool validates its arguments with a Pydantic schema, calls the advising core
and returns a ToolResult:

* content  - compact JSON handed back to the LLM (what the model "observes")
* summary  - one line for the reasoning-trace panel in the UI
* artifact - rich payload for the UI only (chart image, table); never sent to the LLM

murshid.agent.tools wraps these as LangChain tools; the offline engine calls them
directly. One implementation, two "brains".
"""
from __future__ import annotations

import base64
import inspect
import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from pydantic import BaseModel, ValidationError

from ..core import charts, policy
from ..core.advising import Advisor, AdvisingError
from . import schemas as S
from .session import current_student

_ADVISOR: Advisor | None = None


def advisor() -> Advisor:
    global _ADVISOR
    if _ADVISOR is None:
        _ADVISOR = Advisor()
    return _ADVISOR


@dataclass
class ToolResult:
    content: str
    summary: str
    artifact: dict | None = None
    data: Any = None
    ok: bool = True
    ms: float = 0.0


@dataclass
class ToolSpec:
    name: str
    description: str
    schema: type[BaseModel]
    fn: Callable[..., ToolResult]
    module: str  # which course module the tool illustrates


REGISTRY: dict[str, ToolSpec] = {}


def register(name: str, schema: type[BaseModel], module: str):
    def deco(fn):
        REGISTRY[name] = ToolSpec(name, inspect.cleandoc(fn.__doc__ or ""), schema, fn, module)
        return fn
    return deco


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _img(png: bytes) -> dict:
    return {"image": "data:image/png;base64," + base64.b64encode(png).decode()}


def execute(name: str, args: dict | None = None) -> ToolResult:
    """Validate arguments, run the tool, and turn any failure into a readable error."""
    t0 = time.perf_counter()
    spec = REGISTRY.get(name)
    if spec is None:
        res = ToolResult(_json({"error": f"Unknown tool '{name}'. Available: {', '.join(REGISTRY)}"}),
                         f"unknown tool {name}", ok=False)
    else:
        try:
            parsed = spec.schema.model_validate(args or {})
            res = spec.fn(**parsed.model_dump())
        except ValidationError as e:
            problems = "; ".join(f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors())
            res = ToolResult(_json({"error": f"Invalid arguments for {name}: {problems}. Fix them and retry."}),
                             f"invalid arguments: {problems}", ok=False)
        except AdvisingError as e:
            res = ToolResult(_json({"error": str(e)}), str(e), ok=False)
    res.ms = round((time.perf_counter() - t0) * 1000, 1)
    return res


# --------------------------------------------------------------------------- tools
@register("get_student_profile", S.NoArgs, "M1 · tool calling")
def get_student_profile() -> ToolResult:
    """Get the signed-in student's academic snapshot: cumulative GPA (5.00 scale), rating,
    standing and warnings, earned and in-progress credits, failed courses and alerts.
    Call this first for any question about how the student is doing."""
    p = advisor().profile(current_student())
    return ToolResult(_json(p), f"CGPA {p['cgpa']:.2f} · {p['standing']['status']} · "
                                f"{p['earned_credits']}/{p['required_credits']} credits", data=p)


@register("get_transcript", S.TranscriptArgs, "M1 · tool calling")
def get_transcript(term: str | None = None) -> ToolResult:
    """Get the signed-in student's grades by term, with the term GPA and the cumulative GPA
    after each term. Optionally limit to one Hijri term code such as '1447-2'."""
    t = advisor().transcript(current_student(), term)
    return ToolResult(_json(t), f"{len(t['terms'])} term(s) of grades", data=t)


@register("check_prerequisites", S.CourseArgs, "M1 · tool calling")
def check_prerequisites(course_code: str) -> ToolResult:
    """Check whether the student can register a course next term: the status of each
    prerequisite (passed / in progress / missing), plus offering and senior-standing rules."""
    r = advisor().prereq_status(current_student(), course_code)
    return ToolResult(_json(r), f"{r['course']}: {r['status']}", data=r)


@register("list_eligible_courses", S.NoArgs, "M1 · tool calling")
def list_eligible_courses() -> ToolResult:
    """List every course the student can register next term, highest priority first
    (failed courses to retake, then courses that unlock the most), plus the most
    important blocked courses and why they are blocked."""
    r = advisor().eligible_courses(current_student())
    prov = sum(e["provisional"] for e in r["eligible"])
    return ToolResult(_json(r), f"{len(r['eligible'])} eligible ({prov} provisional), "
                                f"{len(r['blocked'])} blocked", data=r)


@register("simulate_gpa", S.SimulateArgs, "M2 · structured arguments")
def simulate_gpa(grades: list[dict], default_grade: str | None = None) -> ToolResult:
    """What-if calculator: projected term GPA, cumulative GPA and standing if this term's
    in-progress courses end with the given grades. Use default_grade for 'the rest'."""
    r = advisor().simulate(current_student(), {g["course_code"]: g["grade"] for g in grades}, default_grade)
    return ToolResult(_json(r), f"term {r['term_gpa']:.2f} → CGPA {r['cgpa_before']:.2f} → "
                                f"{r['cgpa_after']:.2f} ({r['standing_after']['status']})", data=r)


@register("required_gpa_for_target", S.TargetArgs, "M2 · structured arguments")
def required_gpa_for_target(target_cgpa: float) -> ToolResult:
    """Compute the term GPA the student needs this term to reach a target cumulative GPA
    (for example 2.00 to lift an academic warning, or 4.75 for First Class Honours)."""
    r = advisor().required_term_gpa(current_student(), target_cgpa)
    return ToolResult(_json(r), f"needs term GPA {r['required_term_gpa']:.2f} for {target_cgpa:.2f} "
                                f"({'feasible' if r['feasible'] else 'not feasible'})", data=r)


@register("estimate_graduation", S.GraduationArgs, "M1 · tool calling")
def estimate_graduation(assume_failed_courses: list[str] | None = None) -> ToolResult:
    """Estimate the earliest graduation term by scheduling the remaining degree around
    prerequisite chains, course offerings and the credit limit. Optionally assume some
    in-progress courses are failed, to measure the delay ('what if I fail X?')."""
    r = advisor().graduation_estimate(current_student(), assume_failed_courses or [])
    extra = (f" (+{r['delay_caused_by_assumed_failures']} term delay)" if assume_failed_courses else "")
    return ToolResult(_json(r), f"graduation {r['expected_graduation']}{extra}", data=r)


@register("degree_audit", S.NoArgs, "M1 · tool calling")
def degree_audit() -> ToolResult:
    """Credits earned, in progress and remaining for each degree requirement, with the
    remaining core courses and how many electives are still needed."""
    r = advisor().degree_audit(current_student())
    return ToolResult(_json(r), f"{r['earned_credits']}/{r['required_credits']} credits "
                                f"({r['percent_complete']}%)", data=r)


@register("course_info", S.CourseArgs, "M1 · tool calling")
def course_info(course_code: str) -> ToolResult:
    """Catalogue facts for one course: prerequisites, what it unlocks, next term's sections
    with open seats, and the anonymised historical pass rate and grade distribution."""
    r = advisor().course_info(course_code)
    h = r["history"]
    return ToolResult(_json(r), f"{r['code']}: pass rate {h['pass_rate_pct']}% · "
                                f"{len(r['sections_next_term'])} section(s) next term", data=r)


@register("build_semester_plan", S.PlanArgs, "M1 · tool calling")
def build_semester_plan(max_credits: int | None = None, avoid_days: list[str] | None = None) -> ToolResult:
    """Build a clash-free timetable for next term from the eligible courses, respecting the
    student's credit limit, open seats and any days to avoid."""
    r = advisor().semester_plan(current_student(), max_credits, avoid_days)
    table = [[c["code"], c["title"], str(c["credits"]), c["section"], c["days"], c["time"],
              "yes" if c["provisional"] else "no"] for c in r["courses"]]
    art = {"table": {"columns": ["Course", "Title", "Cr", "Sec", "Days", "Time", "Provisional"], "rows": table}}
    return ToolResult(_json(r), f"{len(r['courses'])} courses · {r['total_credits']}/{r['credit_cap']} credits",
                      artifact=art, data=r)


@register("search_policy", S.PolicyArgs, "M1 · grounding")
def search_policy(question: str) -> ToolResult:
    """Search the academic policy handbook (grading, GPA, warnings, dismissal, load limits,
    repeats, withdrawal, honours, graduation) and return matching rules with sources.
    Use it to ground every statement about regulations."""
    hits = policy.search(question)
    return ToolResult(_json({"matches": hits} if hits else {"matches": [], "note": "No matching rule."}),
                      ", ".join(h["title"] for h in hits) or "no match", data=hits)


@register("plot_chart", S.ChartArgs, "M3 · data visualisation")
def plot_chart(chart: str, course_code: str | None = None) -> ToolResult:
    """Draw a chart for the student: gpa_trend, grade_distribution, degree_progress,
    graduation_roadmap, or course_outcomes (requires course_code). The image is shown to
    the student automatically; describe its main takeaway in words."""
    a, sid = advisor(), current_student()
    st = a.student(sid)
    name = st.name
    if chart == "gpa_trend":
        hist = a.history(st)
        png = charts.gpa_trend(hist, name, a.policy.warning_threshold)
        facts = {"terms": [(h["label"], h["term_gpa"], h["cgpa"]) for h in hist]}
    elif chart == "grade_distribution":
        grades = [x.grade for x in st.completed]
        png = charts.grade_distribution(grades, name)
        facts = {g: grades.count(g) for g in sorted(set(grades))}
    elif chart == "degree_progress":
        audit = a.degree_audit(sid)
        png = charts.degree_progress(audit, name)
        facts = {c["category"]: f"{c['earned']}/{c['required']}" for c in audit["categories"]}
    elif chart == "graduation_roadmap":
        est = a.graduation_estimate(sid)
        png = charts.roadmap(est, name)
        facts = {"graduation": est["expected_graduation"], "terms": len(est["roadmap"])}
    else:
        if not course_code:
            raise AdvisingError("course_outcomes needs a course_code, e.g. 'CS 211'.")
        info = a.course_info(course_code)
        png = charts.course_outcomes(info)
        facts = {"pass_rate_pct": info["history"]["pass_rate_pct"]}
    return ToolResult(_json({"chart": chart, "shown_to_student": True, "facts": facts}),
                      f"rendered {chart}", artifact=_img(png), data=facts)


def tool_catalog() -> list[dict]:
    return [dict(name=s.name, module=s.module, description=s.description.split("\n")[0])
            for s in REGISTRY.values()]
