"""Advising logic: standing, prerequisites, what-if GPA, planning and graduation.

Every function returns plain dicts (JSON-serialisable) so the same results feed
the LangChain tools, the offline engine, the web UI and the tests.
"""
from __future__ import annotations

import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from functools import cached_property
from itertools import product

from ..config import CURRENT_TERM, PLANNING_TERM, POLICY, Policy
from ..data.catalog import ELECTIVE_COUNTS, PROGRAM_SEMESTERS, REQUIREMENTS, TOTAL_CREDITS
from . import terms
from .db import shared_connection
from .grading import (LETTERS, Attempt, gpa, honours, letter_from_points, normalize_grade,
                      passed, points, rating, round2)


class AdvisingError(ValueError):
    """A user-facing error the agent can read and recover from."""


@dataclass
class Student:
    student_id: str
    name: str
    program: str
    admit_term: str
    advisor: str
    attempts: list[Attempt]

    @property
    def completed(self) -> list[Attempt]:
        return [a for a in self.attempts if a.status == "completed"]

    @property
    def in_progress(self) -> list[Attempt]:
        return [a for a in self.attempts if a.status == "in_progress"]

    @property
    def passed_codes(self) -> set[str]:
        return {a.course for a in self.completed if passed(a.grade)}


def normalize_code(code: str) -> str:
    """'cs211', 'CS-211', ' cs 211 ' -> 'CS 211'."""
    raw = code.strip().upper().replace("-", " ").replace("_", " ")
    letters = "".join(ch for ch in raw if ch.isalpha())
    digits = "".join(ch for ch in raw if ch.isdigit())
    return f"{letters} {digits}" if letters and digits else raw


class Advisor:
    def __init__(self, con: sqlite3.Connection | None = None, policy: Policy = POLICY,
                 current_term: str = CURRENT_TERM, planning_term: str = PLANNING_TERM):
        self.con = con or shared_connection()
        self.policy = policy
        self.current_term = current_term
        self.planning_term = planning_term
        self._cache: dict[str, Student] = {}

    # ------------------------------------------------------------------ catalog
    @cached_property
    def courses(self) -> dict[str, dict]:
        rows = self.con.execute("SELECT * FROM courses").fetchall()
        return {r["code"]: dict(r) for r in rows}

    @cached_property
    def prereqs(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = defaultdict(list)
        for r in self.con.execute("SELECT course_code, prereq_code FROM prerequisites ORDER BY prereq_code"):
            out[r["course_code"]].append(r["prereq_code"])
        return {c: out.get(c, []) for c in self.courses}

    @cached_property
    def dependents(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {c: [] for c in self.courses}
        for course, pres in self.prereqs.items():
            for p in pres:
                out[p].append(course)
        return out

    def downstream(self, code: str) -> list[str]:
        """Every course that (transitively) requires `code`."""
        seen, stack = set(), list(self.dependents.get(code, []))
        while stack:
            c = stack.pop()
            if c not in seen:
                seen.add(c)
                stack.extend(self.dependents.get(c, []))
        return sorted(seen, key=lambda c: (self.courses[c]["level"], c))

    @cached_property
    def chain_depth(self) -> dict[str, int]:
        """Length of the longest chain of *required* courses that starts at each course."""
        memo: dict[str, int] = {}

        def depth(c: str) -> int:
            if c not in memo:
                req = [d for d in self.dependents[c] if not self.is_elective(d)]
                if c == "CS 491":
                    req = req or ["CS 492"]
                memo[c] = 1 + max((depth(d) for d in req), default=0)
            return memo[c]

        return {c: depth(c) for c in self.courses}

    def is_elective(self, code: str) -> bool:
        return self.courses[code]["category"] in ELECTIVE_COUNTS

    def course(self, code: str) -> dict:
        key = normalize_code(code)
        if key not in self.courses:
            close = [c for c in self.courses if c.split()[-1] == key.split()[-1]]
            hint = f" Did you mean {', '.join(close)}?" if close else ""
            raise AdvisingError(f"Unknown course '{code}'.{hint}")
        return self.courses[key]

    def offered_in(self, code: str, term: str) -> bool:
        off = self.courses[code]["offered"]
        return off == "both" or off == str(terms.semester_of(term))

    # ------------------------------------------------------------------ students
    def student(self, sid: str) -> Student:
        if sid not in self._cache:
            self._cache[sid] = self._load_student(sid)
        return self._cache[sid]

    def _load_student(self, sid: str) -> Student:
        row = self.con.execute("SELECT * FROM students WHERE student_id = ?", (sid,)).fetchone()
        if row is None:
            raise AdvisingError(f"No student with ID {sid}.")
        rows = self.con.execute(
            "SELECT e.course_code, e.term_code, e.grade, e.status, c.credits FROM enrollments e "
            "JOIN courses c ON c.code = e.course_code WHERE e.student_id = ? ORDER BY e.term_code, e.id",
            (sid,)).fetchall()
        attempts = [Attempt(r["course_code"], r["term_code"], r["credits"], r["grade"], r["status"]) for r in rows]
        return Student(row["student_id"], row["name"], row["program"], row["admit_term"], row["advisor"], attempts)

    def demo_students(self) -> list[dict]:
        rows = self.con.execute("SELECT student_id, name FROM students WHERE is_demo = 1 ORDER BY student_id")
        return [dict(r) for r in rows]

    def history(self, st: Student) -> list[dict]:
        """Term-by-term GPA, cumulative GPA and academic standing."""
        out, seen, warnings = [], [], 0
        for t in sorted({a.term for a in st.completed}, key=terms.index):
            seen += [a for a in st.completed if a.term == t]
            _, tcr, tgpa = gpa([a for a in st.completed if a.term == t], self.policy)
            qp, cr, cgpa = gpa(seen, self.policy)
            warnings = warnings + 1 if cgpa < self.policy.warning_threshold else 0
            out.append(dict(term=t, label=terms.short(t), term_gpa=round2(tgpa), term_credits=tcr,
                            cgpa=round2(cgpa), quality_points=qp, attempted_credits=cr,
                            warning=cgpa < self.policy.warning_threshold, consecutive_warnings=warnings))
        return out

    def standing(self, cgpa: float, consecutive_warnings: int) -> dict:
        p = self.policy
        if consecutive_warnings >= p.max_consecutive_warnings:
            status = "Dismissed (academic)"
        elif consecutive_warnings:
            status = (f"Academic warning #{consecutive_warnings} "
                      f"(dismissal at {p.max_consecutive_warnings} consecutive)")
        elif cgpa < p.warning_threshold + p.at_risk_margin:
            status = "Good standing - at risk"
        else:
            status = "Good standing"
        return dict(status=status, on_warning=consecutive_warnings > 0,
                    consecutive_warnings=consecutive_warnings,
                    margin_above_warning_line=round2(cgpa - p.warning_threshold))

    def max_load(self, cgpa: float, on_warning: bool) -> int:
        if on_warning:
            return self.policy.max_load_on_warning
        if cgpa >= self.policy.high_gpa_threshold:
            return self.policy.max_load_high_gpa
        return self.policy.max_load

    def earned_credits(self, st: Student) -> int:
        return sum(self.courses[c]["credits"] for c in st.passed_codes)

    def outstanding_failures(self, st: Student) -> list[str]:
        failed = {a.course for a in st.completed if not passed(a.grade)}
        return sorted(failed - st.passed_codes)

    # ------------------------------------------------------------------ tools
    def profile(self, sid: str) -> dict:
        st = self.student(sid)
        hist = self.history(st)
        qp, cr, cgpa = gpa(st.completed, self.policy)
        warnings = hist[-1]["consecutive_warnings"] if hist else 0
        stand = self.standing(cgpa, warnings)
        earned = self.earned_credits(st)
        ip = st.in_progress
        failures = self.outstanding_failures(st)
        retaking = {a.course for a in ip}
        alerts = []
        for f in failures:
            down = self.downstream(f)
            gate = (f"it gates {len(down)} later courses ({sum(self.courses[d]['credits'] for d in down)} credits)"
                    if down else "it is a required course with no follow-on courses")
            alerts.append(f"{f} {self.courses[f]['title']} is failed and not yet passed"
                          f"{' (being retaken now)' if f in retaking else ' (not yet retaken)'}; {gate}.")
        if stand["on_warning"]:
            left = self.policy.max_consecutive_warnings - stand["consecutive_warnings"]
            alerts.append(f"On academic warning: {left} more consecutive warning{'s' if left != 1 else ''} "
                          f"would mean dismissal.")
        elif stand["status"].endswith("at risk"):
            alerts.append(f"Cumulative GPA is only {stand['margin_above_warning_line']:.2f} above the "
                          f"{self.policy.warning_threshold:.2f} warning line.")
        has_failure = any(not passed(a.grade) for a in st.completed)
        hon = honours(cgpa, has_failure, self.policy)
        if not has_failure and not hon and cgpa >= self.policy.second_honours - 0.2:
            alerts.append(f"{self.policy.second_honours:.2f}+ earns Second Class Honours; "
                          f"{self.policy.first_honours:.2f}+ earns First Class Honours.")
        elif hon == "Second Class Honours":
            gap = self.policy.first_honours - cgpa
            alerts.append(f"On track for Second Class Honours; {gap:.2f} short of First Class Honours "
                          f"({self.policy.first_honours:.2f}).")
        return dict(
            student_id=st.student_id, name=st.name, program=st.program,
            admitted=terms.label(st.admit_term), advisor=st.advisor,
            semester_number=terms.distance(st.admit_term, self.current_term) + 1,
            cgpa=round2(cgpa), cgpa_exact=round(cgpa, 4), scale="5.00", rating=rating(cgpa, self.policy),
            quality_points=qp, attempted_credits=cr, earned_credits=earned,
            required_credits=TOTAL_CREDITS, percent_complete=round(100 * earned / TOTAL_CREDITS, 1),
            standing=stand, honours_track=hon,
            current_term=terms.label(self.current_term),
            in_progress=[dict(code=a.course, title=self.courses[a.course]["title"], credits=a.credits)
                         for a in ip],
            in_progress_credits=sum(a.credits for a in ip),
            outstanding_failed_courses=failures,
            max_load_next_term=self.max_load(cgpa, stand["on_warning"]),
            alerts=alerts,
        )

    def transcript(self, sid: str, term: str | None = None) -> dict:
        st = self.student(sid)
        hist = {h["term"]: h for h in self.history(st)}
        all_terms = sorted({a.term for a in st.attempts}, key=terms.index)
        if term:
            if term not in all_terms:
                raise AdvisingError(f"No records for term {term}. Terms on record: {', '.join(all_terms)}.")
            all_terms = [term]
        out = []
        for t in all_terms:
            rows = [a for a in st.attempts if a.term == t]
            out.append(dict(
                term=t, label=terms.label(t),
                status="in progress" if all(a.status == "in_progress" for a in rows) else "completed",
                courses=[dict(code=a.course, title=self.courses[a.course]["title"], credits=a.credits,
                              grade=a.grade or "IP", points=points(a.grade) if a.grade else None) for a in rows],
                term_gpa=hist.get(t, {}).get("term_gpa"), cgpa_after=hist.get(t, {}).get("cgpa"),
                warning=hist.get(t, {}).get("warning", False)))
        return dict(student_id=sid, name=st.name, terms=out)

    def prereq_status(self, sid: str, code: str, term: str | None = None) -> dict:
        st = self.student(sid)
        c = self.course(code)
        term = term or self.planning_term
        code = c["code"]
        in_prog = {a.course for a in st.in_progress}
        passed_codes = st.passed_codes
        if code in passed_codes:
            return dict(course=code, title=c["title"], eligible=False, status="already passed", prerequisites=[])
        if code in in_prog:
            return dict(course=code, title=c["title"], eligible=False, status="currently enrolled",
                        prerequisites=[])
        items, missing, pending = [], [], []
        for p in self.prereqs[code]:
            if p in passed_codes:
                s = "passed"
            elif p in in_prog:
                s = "in progress - must pass this term"
                pending.append(p)
            else:
                s = "missing"
                missing.append(p)
            items.append(dict(code=p, title=self.courses[p]["title"], status=s))
        reasons = []
        if missing:
            reasons.append(f"missing prerequisite(s): {', '.join(missing)}")
        if not self.offered_in(code, term):
            reasons.append(f"not offered in {terms.short(term)} (offered in "
                           f"{'first' if c['offered'] == '1' else 'second'} semesters only)")
        if code == "CS 491":
            projected = self.earned_credits(st) + sum(a.credits for a in st.in_progress)
            if projected < self.policy.senior_standing_credits:
                reasons.append(f"needs senior standing ({self.policy.senior_standing_credits} earned credits; "
                               f"projected {projected})")
        eligible = not reasons
        status = ("eligible" if eligible and not pending else
                  "provisionally eligible" if eligible else "not eligible")
        return dict(course=code, title=c["title"], term=terms.label(term), eligible=eligible,
                    provisional=bool(pending) and eligible, status=status, prerequisites=items,
                    pending_prerequisites=pending, reasons=reasons,
                    unlocks=len(self.downstream(code)))

    def eligible_courses(self, sid: str, term: str | None = None) -> dict:
        st = self.student(sid)
        term = term or self.planning_term
        in_prog = {a.course for a in st.in_progress}
        done = st.passed_codes | in_prog
        failures = set(self.outstanding_failures(st)) - in_prog
        elective_have = {k: sum(1 for c in done if self.courses[c]["category"] == k) for k in ELECTIVE_COUNTS}
        eligible, blocked = [], []
        for code, c in self.courses.items():
            if code in done:
                continue
            if self.is_elective(code) and elective_have[c["category"]] >= ELECTIVE_COUNTS[c["category"]]:
                continue
            ps = self.prereq_status(sid, code, term)
            down = self.downstream(code)
            if ps["eligible"]:
                reason = ("retake a failed course" if code in failures else
                          f"unlocks {len(down)} course(s)" if down else c["category"].lower())
                eligible.append(dict(code=code, title=c["title"], credits=c["credits"], category=c["category"],
                                     level=c["level"], provisional=ps["provisional"],
                                     pending_prerequisites=ps["pending_prerequisites"], unlocks=len(down),
                                     chain_depth=self.chain_depth[code], retake=code in failures,
                                     reason=reason))
            elif not self.is_elective(code):
                blocked.append(dict(code=code, title=c["title"], level=c["level"], reasons=ps["reasons"]))
        eligible.sort(key=lambda e: (not e["retake"], self.is_elective(e["code"]) or
                                     e["category"] == "Free Elective", -e["chain_depth"], -e["unlocks"],
                                     e["level"], e["code"]))
        nearest = min((b["level"] for b in blocked), default=0)
        blocked = [b for b in blocked if b["level"] <= nearest + 1]
        return dict(term=terms.label(term), eligible=eligible, blocked=blocked[:8],
                    note=("Courses marked provisional depend on passing this term's in-progress "
                          "prerequisites." if any(e["provisional"] for e in eligible) else ""))

    def _counted_after(self, st: Student, hypothetical: list[Attempt]) -> list[Attempt]:
        return st.completed + hypothetical

    def simulate(self, sid: str, grades: dict[str, str], default_grade: str | None = None) -> dict:
        """What-if: projected GPA if this term's in-progress courses end with the given grades."""
        st = self.student(sid)
        ip = {a.course: a for a in st.in_progress}
        if not ip:
            raise AdvisingError("No courses are in progress this term, so there is nothing to simulate.")
        wanted = {}
        for code, g in grades.items():
            key = self.course(code)["code"]
            if key not in ip:
                raise AdvisingError(
                    f"{key} is not one of this term's courses ({', '.join(ip)}). What-if scenarios apply "
                    f"to the courses you are taking in {terms.short(self.current_term)}.")
            wanted[key] = normalize_grade(g)
        assumed = []
        if default_grade:
            default_grade = normalize_grade(default_grade)
        for code in ip:
            if code not in wanted:
                wanted[code] = default_grade or "C"
                assumed.append(code)
        hypo = [Attempt(c, self.current_term, ip[c].credits, g) for c, g in wanted.items()]
        _, tcr, tgpa = gpa(hypo, self.policy)
        _, _, before = gpa(st.completed, self.policy)
        qp, cr, after = gpa(st.completed + hypo, self.policy)
        hist = self.history(st)
        prev_warn = hist[-1]["consecutive_warnings"] if hist else 0
        warn_now = after < self.policy.warning_threshold
        stand = self.standing(after, prev_warn + 1 if warn_now else 0)
        has_failure = any(not passed(a.grade) for a in st.completed + hypo)
        return dict(
            scenario=[dict(code=c, grade=g, credits=ip[c].credits, assumed=c in assumed) for c, g in wanted.items()],
            assumed_default=(default_grade or "C") if assumed else None,
            term_gpa=round2(tgpa), term_credits=tcr,
            cgpa_before=round2(before), cgpa_after=round2(after), change=round2(after - before),
            standing_after=stand, rating_after=rating(after, self.policy),
            honours_after=honours(after, has_failure, self.policy),
            warning_lifted=bool(prev_warn and not warn_now), new_warning=bool(warn_now and not prev_warn))

    def required_term_gpa(self, sid: str, target_cgpa: float) -> dict:
        st = self.student(sid)
        ip = st.in_progress
        if not ip:
            raise AdvisingError("No courses in progress this term.")
        if not 1.0 <= target_cgpa <= 5.0:
            raise AdvisingError("Target GPA must be between 1.00 and 5.00 on the 5-point scale.")
        base = st.completed
        if self.policy.repeat_policy == "latest_attempt":
            retake = {a.course for a in ip}
            base = [a for a in base if a.course not in retake]
        qp, cr, current = gpa(base, self.policy)
        c = sum(a.credits for a in ip)
        need = (target_cgpa * (cr + c) - qp) / c
        max_qp_cgpa = (qp + 5.0 * c) / (cr + c)
        feasible = need <= 5.0 + 1e-9
        letter = letter_from_points(max(need, 1.0)) if feasible else None
        if not feasible:
            equivalent = "not reachable this term, even with A+ in every course"
        elif need <= 1.0:
            equivalent = "already guaranteed, whatever the grades"
        else:
            equivalent = f"{letter} in every course ({points(letter):.2f}) would be enough"
        return dict(
            target_cgpa=target_cgpa, current_cgpa=round2(gpa(st.completed, self.policy)[2]),
            term_credits=c, required_term_gpa=round2(max(need, 1.0)), feasible=feasible,
            already_guaranteed=need <= 1.0,
            best_possible_cgpa_this_term=round2(max_qp_cgpa),
            equivalent=equivalent,
            courses=[dict(code=a.course, credits=a.credits) for a in ip],
            explanation=(f"({target_cgpa:.2f} x {cr + c} credits - {qp:g} quality points) / {c} "
                         f"in-progress credits = {need:.2f}"))

    def degree_audit(self, sid: str) -> dict:
        st = self.student(sid)
        passed_codes = st.passed_codes
        in_prog = {a.course for a in st.in_progress}
        cats = []
        for cat, need in REQUIREMENTS.items():
            earned = sum(self.courses[c]["credits"] for c in passed_codes if self.courses[c]["category"] == cat)
            prog = sum(self.courses[c]["credits"] for c in in_prog if self.courses[c]["category"] == cat)
            if cat in ELECTIVE_COUNTS:
                remaining_courses = []
                taken = sum(1 for c in passed_codes | in_prog if self.courses[c]["category"] == cat)
                pick = max(0, ELECTIVE_COUNTS[cat] - taken)
                note = f"choose {pick} more" if pick else "complete"
            else:
                remaining_courses = sorted(
                    [c for c, v in self.courses.items() if v["category"] == cat and c not in passed_codes
                     and c not in in_prog], key=lambda c: (self.courses[c]["level"], c))
                note = ""
            cats.append(dict(category=cat, required=need, earned=min(earned, need), in_progress=prog,
                             remaining=max(0, need - earned - prog), remaining_courses=remaining_courses,
                             note=note))
        earned = self.earned_credits(st)
        return dict(program=st.program, required_credits=TOTAL_CREDITS, earned_credits=earned,
                    in_progress_credits=sum(a.credits for a in st.in_progress),
                    remaining_credits=TOTAL_CREDITS - earned - sum(a.credits for a in st.in_progress),
                    percent_complete=round(100 * earned / TOTAL_CREDITS, 1), categories=cats)

    def _schedule(self, done: set[str], earned: int, start: str, max_load: int) -> list[dict]:
        """Greedy list scheduling of the remaining degree, longest prerequisite chain first."""
        required = [c for c in self.courses if not self.is_elective(c) and c not in done]
        elect_need = {k: n - sum(1 for c in done if self.courses[c]["category"] == k)
                      for k, n in ELECTIVE_COUNTS.items()}
        pool = [c for c in self.courses if self.is_elective(c) and c not in done]
        plan, term, guard = [], start, 0
        while (required or any(v > 0 for v in elect_need.values())) and guard < 24:
            guard += 1
            avail = []
            for c in required + pool:
                if self.is_elective(c) and elect_need[self.courses[c]["category"]] <= 0:
                    continue
                if not self.offered_in(c, term) or not all(p in done for p in self.prereqs[c]):
                    continue
                if c == "CS 491" and earned < self.policy.senior_standing_credits:
                    continue
                avail.append(c)
            avail.sort(key=lambda c: (self.is_elective(c), -self.chain_depth[c], self.courses[c]["level"], c))
            load, picked = 0, []
            for c in avail:
                cr = self.courses[c]["credits"]
                cat = self.courses[c]["category"]
                if load + cr > max_load:
                    continue
                if cat in elect_need:
                    if elect_need[cat] <= 0:
                        continue
                    elect_need[cat] -= 1
                picked.append(c)
                load += cr
            if picked:
                plan.append(dict(term=term, label=terms.short(term), courses=picked, credits=load))
                done |= set(picked)
                earned += load
                required = [c for c in required if c not in picked]
                pool = [c for c in pool if c not in picked]
            term = terms.next_term(term)
        return plan

    def graduation_estimate(self, sid: str, assume_fail: list[str] | None = None) -> dict:
        st = self.student(sid)
        assume_fail = [self.course(c)["code"] for c in (assume_fail or [])]
        in_prog = {a.course for a in st.in_progress}
        bad = [c for c in assume_fail if c not in in_prog]
        if bad:
            raise AdvisingError(f"{', '.join(bad)} is not in progress this term; only current courses can be "
                                f"assumed failed.")
        _, _, cgpa = gpa(st.completed, self.policy)
        hist = self.history(st)
        on_warning = bool(hist and hist[-1]["consecutive_warnings"])
        load = self.max_load(cgpa, on_warning)

        def run(fails: list[str]) -> list[dict]:
            done = set(st.passed_codes) | (in_prog - set(fails))
            earned = sum(self.courses[c]["credits"] for c in done)
            return self._schedule(done, earned, self.planning_term, load)

        plan = run(assume_fail)
        base = run([]) if assume_fail else plan
        on_time = terms.add(st.admit_term, PROGRAM_SEMESTERS - 1)
        grad = plan[-1]["term"] if plan else self.current_term
        base_grad = base[-1]["term"] if base else self.current_term
        return dict(
            assumptions=(f"passes all in-progress courses except {', '.join(assume_fail)}" if assume_fail
                         else "passes all in-progress courses") + f"; at most {load} credits per term",
            expected_graduation=terms.label(grad), expected_graduation_code=grad,
            on_time_graduation=terms.label(on_time),
            semesters_late=max(0, terms.distance(on_time, grad)),
            remaining_terms=len(plan), roadmap=plan,
            delay_caused_by_assumed_failures=(terms.distance(base_grad, grad) if assume_fail else 0),
            baseline_graduation=terms.label(base_grad) if assume_fail else None,
            critical_path_note=("The longest remaining prerequisite chain and course offerings, not credits, "
                                "set the earliest graduation term."))

    def course_info(self, code: str) -> dict:
        c = dict(self.course(code))
        code = c["code"]
        secs = self.con.execute(
            "SELECT section, instructor, days, start_time, end_time, room, capacity, enrolled FROM sections "
            "WHERE term_code = ? AND course_code = ? ORDER BY section", (self.planning_term, code)).fetchall()
        rows = self.con.execute(
            "SELECT term_code, students, passed, pass_rate_pct, avg_grade_points FROM v_course_outcomes "
            "WHERE course_code = ? ORDER BY term_code", (code,)).fetchall()
        dist = self.con.execute(
            "SELECT grade, COUNT(*) n FROM enrollments WHERE course_code = ? AND status = 'completed' "
            "GROUP BY grade", (code,)).fetchall()
        total = sum(r["n"] for r in dist)
        grade_dist = {g: 0 for g in LETTERS}
        for r in dist:
            grade_dist[r["grade"]] = r["n"]
        if total < 5:
            grade_dist, total = {}, 0
        students = sum(r["students"] for r in rows)
        return dict(
            code=code, title=c["title"], credits=c["credits"], level=c["level"], category=c["category"],
            description=c["description"],
            offered={"both": "every semester", "1": "first semesters only", "2": "second semesters only"}[c["offered"]],
            prerequisites=[dict(code=p, title=self.courses[p]["title"]) for p in self.prereqs[code]],
            directly_unlocks=self.dependents[code], total_downstream_courses=len(self.downstream(code)),
            sections_next_term=[dict(section=s["section"], instructor=s["instructor"], days=s["days"],
                                     time=f"{s['start_time']}-{s['end_time']}", room=s["room"],
                                     seats_left=s["capacity"] - s["enrolled"]) for s in secs],
            history=dict(terms=len(rows), students=students,
                         pass_rate_pct=round(100 * sum(r["passed"] for r in rows) / students, 1) if students else None,
                         avg_grade_points=round(sum(r["avg_grade_points"] * r["students"] for r in rows) / students, 2)
                         if students else None,
                         grade_distribution=grade_dist, graded_attempts=total),
            privacy_note="Outcomes are aggregated; groups under 5 students are suppressed.")

    # ------------------------------------------------------------------ planner
    @staticmethod
    def _minutes(hhmm: str) -> int:
        h, m = hhmm.split(":")
        return int(h) * 60 + int(m)

    def _clash(self, a: dict, b: dict) -> bool:
        if not set(a["days"].split()) & set(b["days"].split()):
            return False
        return (self._minutes(a["start_time"]) < self._minutes(b["end_time"]) and
                self._minutes(b["start_time"]) < self._minutes(a["end_time"]))

    def semester_plan(self, sid: str, max_credits: int | None = None,
                      avoid_days: list[str] | None = None) -> dict:
        prof = self.profile(sid)
        cap_allowed = prof["max_load_next_term"]
        cap = min(max_credits, cap_allowed) if max_credits else cap_allowed
        if cap < self.policy.min_load:
            cap_note = f"Below the {self.policy.min_load}-credit minimum load; needs advisor approval."
        else:
            cap_note = ""
        avoid = {d.strip()[:3].title() for d in (avoid_days or [])}
        elig = self.eligible_courses(sid)["eligible"]
        sections: dict[str, list[dict]] = {}
        skipped_full = []
        for e in elig:
            rows = self.con.execute(
                "SELECT * FROM sections WHERE term_code = ? AND course_code = ? ORDER BY section",
                (self.planning_term, e["code"])).fetchall()
            opts = []
            for r in rows:
                r = dict(r)
                if r["enrolled"] >= r["capacity"]:
                    skipped_full.append(f"{e['code']}-{r['section']}")
                    continue
                if avoid & set(r["days"].split()):
                    continue
                opts.append(r)
            sections[e["code"]] = opts

        chosen: list[tuple[dict, dict]] = []
        load = 0
        dropped = []
        for e in elig:
            if load + e["credits"] > cap:
                continue
            opts = sections.get(e["code"], [])
            fit = next((s for s in opts if not any(self._clash(s, cs) for _, cs in chosen)), None)
            if fit is None and opts:
                # try re-arranging earlier picks (small backtracking search)
                trial = [(ce, [s for s in sections[ce["code"]]]) for ce, _ in chosen] + [(e, opts)]
                for combo in product(*[o for _, o in trial]):
                    if all(not self._clash(x, y) for i, x in enumerate(combo) for y in combo[i + 1:]):
                        chosen = [(ce, s) for (ce, _), s in zip(trial[:-1], combo[:-1])]
                        fit = combo[-1]
                        break
            if fit is None:
                if not opts:
                    full = any(x.startswith(e["code"] + "-") for x in skipped_full)
                    why = ("sections are full or fall on avoided days" if full and avoid else
                           "all sections are full" if full else "no section fits the day preferences")
                else:
                    hits = sorted({ce["code"] for ce, cs in chosen for s in opts if self._clash(s, cs)})
                    why = f"every open section clashes with {', '.join(hits)}"
                dropped.append(dict(code=e["code"], reason=why))
                continue
            chosen.append((e, fit))
            load += e["credits"]
        courses = [dict(code=e["code"], title=e["title"], credits=e["credits"], section=s["section"],
                        instructor=s["instructor"], days=s["days"], time=f"{s['start_time']}-{s['end_time']}",
                        room=s["room"], seats_left=s["capacity"] - s["enrolled"], provisional=e["provisional"],
                        why=e["reason"]) for e, s in chosen]
        return dict(term=terms.label(self.planning_term), total_credits=load, credit_cap=cap,
                    cap_reason=("academic warning limit" if prof["standing"]["on_warning"] else
                                "high-GPA limit" if cap_allowed > self.policy.max_load else "standard limit"),
                    courses=courses, skipped_full_sections=skipped_full, not_scheduled=dropped,
                    notes=[n for n in [cap_note,
                                       (f"Only {load} credits fit, below the {self.policy.min_load}-credit minimum; "
                                        "relax the day preferences or ask your advisor.")
                                       if load < self.policy.min_load else "",
                                       "Provisional courses require passing this term's prerequisites." if any(
                                           c["provisional"] for c in courses) else ""] if n])
