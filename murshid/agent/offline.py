"""Offline engine: a deterministic workflow that routes questions to the same tools.

It needs no LLM and no internet, so the demo still works in a classroom with no
Wi-Fi. It is also the "workflow" baseline from Module 1 (comparing AI system
designs): fixed rules are predictable but brittle, while the LLM agent handles
open-ended language. Both use exactly the same validated tools.
"""
from __future__ import annotations

import re
import time
import uuid
from typing import Iterator

from ..core import terms
from .session import current_student
from .toolkit import REGISTRY, ToolResult, advisor, execute

GRADE = r"(A\+|A|B\+|B|C\+|C|D\+|D|F)"
REST = r"(?:the rest|everything else|all (?:the )?others|the others|other courses|the other courses|remaining courses|all other courses|rest)"
DAYS = {"sun": "Sun", "mon": "Mon", "tue": "Tue", "wed": "Wed", "thu": "Thu"}
ALIASES = {
    "data structures": "CS 211", "algorithms": "CS 212", "linear algebra": "MATH 201",
    "calculus ii": "MATH 102", "calculus 2": "MATH 102", "calculus i": "MATH 101", "calculus 1": "MATH 101",
    "databases": "CS 241", "database": "CS 241", "operating systems": "CS 251", "discrete math": "MATH 151",
    "statistics": "STAT 201", "probability": "STAT 201", "networks": "CS 321", "ai course": "CS 311",
    "machine learning": "CS 351", "software engineering ii": "CS 362", "software engineering 2": "CS 362",
    "research methods": "CS 391", "theory of computation": "CS 271", "compilers": "CS 371",
    "graduation project": "CS 491", "islamic culture iv": "ISLM 104", "programming ii": "CS 112",
    "programming 2": "CS 112", "physics": "PHYS 101", "hci": "CS 341", "ethics": "CS 431",
}


class Router:
    def __init__(self):
        self.a = advisor()
        names = {v["title"].lower(): k for k, v in self.a.courses.items()}
        names.update(ALIASES)
        self.names = sorted(names.items(), key=lambda kv: -len(kv[0]))

    # ---------------------------------------------------------------- parsing
    def mentions(self, text: str) -> list[tuple[int, int, str]]:
        """(start, end, code) for every course mentioned by code or by name."""
        found = []
        for m in re.finditer(r"\b([A-Za-z]{2,4})\s?-?(\d{3})\b", text):
            code = f"{m.group(1).upper()} {m.group(2)}"
            if code in self.a.courses:
                found.append((m.start(), m.end(), code))
        low = text.lower()
        taken = [(s, e) for s, e, _ in found]
        for name, code in self.names:
            for m in re.finditer(r"\b" + re.escape(name) + r"\b", low):
                if not any(s < m.end() and m.start() < e for s, e in taken):
                    found.append((m.start(), m.end(), code))
                    taken.append((m.start(), m.end()))
        return sorted(found)

    def scenarios(self, text: str) -> list[dict]:
        """Split 'what if' questions into scenarios of {course: grade} + default grade."""
        parts = re.split(r"(?i)\b(?:and\s+)?what if\b|\?\s*(?=and\b)", text)
        parts = [p for p in parts if p and p.strip(" ?.,")]
        out, last_course, default = [], None, None
        for part in parts:
            ms = self.mentions(part)
            grades: dict[str, str] = {}
            for m in re.finditer(GRADE + r"\s+(?:in|for|on)\s+", part):
                after = [c for s, e, c in ms if s >= m.end() and s - m.end() <= 3]
                rest = re.match(REST, part[m.end():], re.I)
                if after:
                    grades[after[0]] = m.group(1)
                elif rest:
                    default = m.group(1)
            for s, e, c in ms:
                m = re.match(r"\s*(?:=|:|->|—|-)?\s*" + GRADE + r"(?![A-Za-z+])", part[e:])
                if m and c not in grades:
                    grades[c] = m.group(1)
            for m in re.finditer(r"(?i)\bfail(?:s|ed|ing)?\s+(?:in\s+)?(it|that|this)?", part):
                after = [c for s, e, c in ms if s >= m.start()]
                target = after[0] if after and not m.group(1) else last_course
                if target:
                    grades[target] = "F"
            m = re.search(REST + r"\s*(?:=|:|at|with|get)?\s*(?:an?\s+)?" + GRADE + r"(?![A-Za-z+])", part, re.I)
            if m:
                default = m.group(1).upper()
            if ms:
                last_course = ms[-1][2]
            if grades:
                out.append({"grades": grades, "default": default})
        return out

    @staticmethod
    def target(text: str) -> float | None:
        low = text.lower()
        if re.search(r"(lift|get off|remove|clear|escape|out of|avoid).{0,20}warning|warning.{0,20}(lift|removed)", low):
            return 2.0
        if re.search(r"second[- ]class hono", low):
            return 4.25
        if re.search(r"hono(u)?rs", low):
            return 4.75
        for m in re.finditer(r"(?<![\d.])([1-5](?:\.\d{1,2})?)(?![\d.])", text):
            v = float(m.group(1))
            if 1.0 <= v <= 5.0 and ("." in m.group(1) or re.search(r"(gpa|cgpa|average|reach|get to)", low)):
                return v
        return None

    # ---------------------------------------------------------------- routing
    def route(self, q: str) -> tuple[str, list[tuple[str, dict]]]:
        low = q.lower().strip()
        me = current_student()
        ids = re.findall(r"\bS-\d{4}\b", q, re.I)
        other = [i for i in ids if i.upper() != me]
        if other or re.search(r"\b(another|other|someone else'?s?|my friend'?s?|classmates?'?s?)\b.{0,30}"
                              r"(grade|gpa|transcript|record|mark|result)", low) or \
                re.search(r"\b(?!my\b)[a-z]+'s (grades|gpa|transcript|records?|marks|results)\b", low):
            return "privacy", []
        if re.fullmatch(r"(hi|hello|hey|salam|assalamu alaikum|help|what can you do\??|who are you\??)[.! ]*", low) \
                or re.fullmatch(r"(مرحبا|السلام عليكم|هلا)[.! ]*", q.strip()):
            return "help", []

        calls: list[tuple[str, dict]] = []
        ms = self.mentions(q)
        codes = list(dict.fromkeys(c for _, _, c in ms))
        wants_chart = bool(re.search(r"\b(chart|plot|graph|visuali[sz]e|draw|trend|roadmap)\b|رسم|منحنى", low))
        asks_grad = bool(re.search(r"graduat|finish (my|the) degree|on time|how many (semesters|terms) left|تخرج", low))
        scen = self.scenarios(q) if re.search(r"\bif\b|what if|لو ", low) else []

        if scen:
            for s in scen:
                calls.append(("simulate_gpa", {"grades": [{"course_code": c, "grade": g.upper()}
                                                          for c, g in s["grades"].items()],
                                               "default_grade": (s["default"] or None) and s["default"].upper()}))
            fails = sorted({c for s in scen for c, g in s["grades"].items() if g.upper() == "F"})
            if fails and (asks_grad or re.search(r"delay|late|affect", low)):
                calls.append(("estimate_graduation", {"assume_failed_courses": fails}))
            return "what_if", calls

        tgt = self.target(q)
        if tgt and re.search(r"\b(need|needed|required|require|must|have to|to reach|to get|to raise|to lift|"
                             r"to hit|minimum)\b|أحتاج|احتاج", low):
            return "target", [("required_gpa_for_target", {"target_cgpa": tgt})]

        if re.search(r"\b(polic(y|ies)|rules?|regulations?|what happens|allowed|dismiss|probation|withdraw|"
                     r"drop a course|repeat(ing)? a course|max(imum)? (load|credits)|how many credits can)\b", low) \
                and not codes:
            return "policy", [("search_policy", {"question": q})]

        if asks_grad:
            fails = [c for c in codes if re.search(r"fail", low)]
            calls.append(("estimate_graduation", {"assume_failed_courses": fails}))
            if wants_chart:
                calls.append(("plot_chart", {"chart": "graduation_roadmap"}))
        if re.search(r"\b(plan|schedule|timetable)\b|what should i (take|register)|build me|جدول|خطة", low):
            args: dict = {}
            m = re.search(r"(?:max(?:imum)?|at most|no more than|up to|only)\s+(\d{1,2})\s*(?:credit|hour|cr)", low)
            if m:
                args["max_credits"] = int(m.group(1))
            avoid = [DAYS[d[:3]] for d in re.findall(r"(?:no|avoid|free on|not on|without)\s+(?:classes\s+on\s+)?"
                                                     r"(sun|mon|tue|wed|thu)[a-z]*", low)]
            if avoid:
                args["avoid_days"] = avoid
            calls.append(("build_semester_plan", args))
        elif re.search(r"(which|what) courses|eligible|can i (take|register)|available courses|next (semester|term)"
                       r"|المواد|المقررات|اسجل", low):
            if codes and re.search(r"can i (take|register)|eligible for|prereq", low):
                calls += [("check_prerequisites", {"course_code": c}) for c in codes[:2]]
            elif not asks_grad:
                calls.append(("list_eligible_courses", {}))
        elif codes and re.search(r"prereq|requirement for|eligible for|can i", low):
            calls += [("check_prerequisites", {"course_code": c}) for c in codes[:2]]
        elif codes and not asks_grad:
            calls.append(("course_info", {"course_code": codes[0]}))
            if wants_chart or re.search(r"distribution|how hard|difficult", low):
                calls.append(("plot_chart", {"chart": "course_outcomes", "course_code": codes[0]}))

        if wants_chart and not any(n == "plot_chart" for n, _ in calls):
            kind = ("grade_distribution" if re.search(r"grade", low) and not re.search(r"gpa", low) else
                    "degree_progress" if re.search(r"progress|degree|credits|audit", low) else
                    "graduation_roadmap" if re.search(r"roadmap", low) else "gpa_trend")
            calls.append(("plot_chart", {"chart": kind}))
        if re.search(r"transcript|my grades|my marks|last (semester|term)|كشف", low) and not wants_chart:
            calls.append(("get_transcript", {"term": self._last_term(low)}))
        if re.search(r"\baudit\b|what'?s left|remaining (courses|credits)|credits (left|remaining)|requirements",
                     low):
            calls.append(("degree_audit", {}))
        asks_status = re.search(r"\b(standing|how am i doing|status|warning|on track|overview|situation|summary)"
                                r"\b|معدل", low) or (re.search(r"\bc?gpa\b|average", low) and not wants_chart)
        if not calls or (asks_status and not any(n == "plot_chart" for n, _ in calls)):
            calls.insert(0, ("get_student_profile", {}))
        return "tools", calls[:4]

    def _last_term(self, low: str) -> str | None:
        if re.search(r"last (semester|term)", low):
            st = self.a.student(current_student())
            done = sorted({x.term for x in st.completed}, key=terms.index)
            return done[-1] if done else None
        return None


# ---------------------------------------------------------------------- composer
def _first(name: str) -> str:
    return name.split()[0]


def _standing_text(p: dict) -> str:
    s = p["standing"]
    if s["on_warning"]:
        left = advisor().policy.max_consecutive_warnings - s["consecutive_warnings"]
        return (f"you are on academic warning #{s['consecutive_warnings']}; {left} more consecutive warning"
                f"{'s' if left > 1 else ''} would mean dismissal")
    if s["status"].endswith("at risk"):
        return f"good standing, but only {s['margin_above_warning_line']:.2f} above the 2.00 warning line"
    return "good standing"


def _fail_notes(scenario: list[dict], results) -> list[str]:
    """GPA is only half the story: a failed gateway course also blocks later courses."""
    if any(n == "estimate_graduation" for n, _, _ in results):
        return []
    a, out = advisor(), []
    for code in sorted({s["code"] for s in scenario if s["grade"] == "F" and not s["assumed"]}):
        down = a.downstream(code)
        if down:
            out.append(f"- **Beyond the GPA:** an F in {code} keeps {len(down)} later courses locked; "
                       f"ask me how it would change your graduation date.")
    return out


def _chart_text(args: dict, facts: dict) -> str:
    kind = args["chart"]
    if kind == "gpa_trend":
        t = facts["terms"]
        low = min(t, key=lambda x: x[1])
        return (f"**Your cumulative GPA went from {t[0][2]:.2f} ({t[0][0]}) to {t[-1][2]:.2f} ({t[-1][0]}).** "
                f"Your weakest term was {low[0]} (term GPA {low[1]:.2f}); the dashed line marks the 2.00 "
                f"warning threshold.")
    if kind == "degree_progress":
        return "**Degree progress by requirement:** " + ", ".join(f"{k} {v}" for k, v in facts.items()) + "."
    if kind == "grade_distribution":
        return "**Your grades so far:** " + ", ".join(f"{k}: {v}" for k, v in facts.items()) + "."
    if kind == "graduation_roadmap":
        return f"**Roadmap to graduation in {facts['graduation']}** ({facts['terms']} more terms)."
    return f"**Historical grade distribution:** {facts.get('pass_rate_pct')}% of attempts passed."


def compose(intent: str, results: list[tuple[str, dict, ToolResult]]) -> str:
    a = advisor()
    st = a.student(current_student())
    first = _first(st.name)
    if intent == "privacy":
        return (f"I can only open **your own** records, {first}. Other students' grades are private: "
                "each student signs in to see their own. This is enforced by design: my tools read the "
                "signed-in student from the session and never accept another student's ID.")
    if intent == "help":
        return (f"Hi {first}! I'm **Murshid**, your academic-advising agent. Try:\n"
                "- *How am I doing?*\n- *Which courses can I register next semester?*\n"
                "- *If I get B+ in Data Structures and B in the rest, what's my GPA?*\n"
                "- *What GPA do I need this term to reach 2.5?*\n"
                "- *When will I graduate? Show my roadmap.*\n- *Plan my timetable, no classes on Thursday.*\n"
                "- *What happens after three academic warnings?*")
    parts: list[str] = []
    sims = [(args, r) for n, args, r in results if n == "simulate_gpa" and r.ok]
    for name, args, r in results:
        if not r.ok:
            parts.append(f"⚠️ {r.summary}")
            continue
        d = r.data
        if name == "get_student_profile":
            lines = [f"**{first}, your cumulative GPA is {d['cgpa']:.2f} / 5.00 ({d['rating']}): "
                     f"{_standing_text(d)}.**",
                     f"- **Progress:** {d['earned_credits']}/{d['required_credits']} credits "
                     f"({d['percent_complete']}%), plus {d['in_progress_credits']} in progress this term "
                     f"({', '.join(c['code'] for c in d['in_progress'])})."]
            lines += [f"- **Watch:** {al}" for al in d["alerts"][:3]]
            if d["honours_track"]:
                lines.append(f"- **Honours:** currently on track for {d['honours_track']}.")
            nxt = ("ask me what grades you need this term, or plan next semester" if d["outstanding_failed_courses"]
                   else "ask me for next term's plan")
            if d["standing"]["on_warning"]:
                nxt = "ask me what term GPA you need to lift the warning"
            lines.append(f"\n**Next step:** {nxt}.")
            parts.append("\n".join(lines))
        elif name == "simulate_gpa" and len(sims) > 1:
            continue
        elif name == "simulate_gpa":
            chosen = ", ".join(f"{s['grade']} in {s['code']}" for s in d["scenario"] if not s["assumed"])
            assumed = [s["code"] for s in d["scenario"] if s["assumed"]]
            head = f"With {chosen}" + (f" and {d['assumed_default']} in the rest" if assumed else "")
            verb = "rises" if d["change"] >= 0 else "falls"
            lines = [f"**{head}, your CGPA {verb} from {d['cgpa_before']:.2f} to {d['cgpa_after']:.2f}** "
                     f"(term GPA {d['term_gpa']:.2f} on {d['term_credits']} credits).",
                     f"- **Standing after the term:** {d['standing_after']['status']}."]
            if d["warning_lifted"]:
                lines.append("- **The academic warning would be lifted.**")
            if d["new_warning"]:
                lines.append("- **This result would trigger an academic warning.**")
            if d["honours_after"]:
                lines.append(f"- Honours track: {d['honours_after']}.")
            if assumed:
                lines.append(f"- Assumed {d['assumed_default']} for: {', '.join(assumed)}.")
            lines += _fail_notes(d["scenario"], results)
            parts.append("\n".join(lines))
        elif name == "required_gpa_for_target":
            if d["already_guaranteed"]:
                parts.append(f"**You will stay at or above {d['target_cgpa']:.2f} whatever your grades this term.**")
            elif not d["feasible"]:
                parts.append(f"**{d['target_cgpa']:.2f} is out of reach this term:** even A+ in every course "
                             f"gives at most {d['best_possible_cgpa_this_term']:.2f}. It needs more than one term.")
            else:
                parts.append(
                    f"**To reach a {d['target_cgpa']:.2f} CGPA you need a term GPA of at least "
                    f"{d['required_term_gpa']:.2f} over your {d['term_credits']} in-progress credits**: "
                    f"{d['equivalent']}.\n- How: {d['explanation']}.\n"
                    f"- Best case this term (all A+): {d['best_possible_cgpa_this_term']:.2f}.")
        elif name == "estimate_graduation":
            lines = []
            if args.get("assume_failed_courses"):
                lines.append(f"**If you fail {', '.join(args['assume_failed_courses'])}, graduation moves to "
                             f"{d['expected_graduation']}**, {d['delay_caused_by_assumed_failures']} term(s) later "
                             f"than the {d['baseline_graduation']} you are on track for now.")
            else:
                late = d["semesters_late"]
                lines.append(f"**Earliest graduation: {d['expected_graduation']}**"
                             + (f", {late} semester{'s' if late > 1 else ''} after the on-time "
                                f"{d['on_time_graduation']}." if late else ", on time."))
            lines += [f"- {t['label']}: {', '.join(t['courses'])} ({t['credits']} cr)" for t in d["roadmap"]]
            lines.append(f"- Assumes the student {d['assumptions']}. {d['critical_path_note']}")
            parts.append("\n".join(lines))
        elif name == "list_eligible_courses":
            el = d["eligible"]
            prov = [e for e in el if e["provisional"]]
            lines = [f"**You can register {len(el)} courses in {terms.short(a.planning_term)}"
                     + (f"; {len(prov)} depend on passing this term's "
                        f"{', '.join(sorted({p for e in prov for p in e['pending_prerequisites']}))}.**"
                        if prov else ".**"),
                     "", "| Course | Title | Cr | Why | Status |", "|---|---|---|---|---|"]
            lines += [f"| {e['code']} | {e['title']} | {e['credits']} | {e['reason']} | "
                      f"{'provisional' if e['provisional'] else 'eligible'} |" for e in el[:10]]
            if d["blocked"]:
                lines.append("\n**Blocked for now:** " + "; ".join(
                    f"{b['code']} ({b['reasons'][0]})" for b in d["blocked"][:5]) + ".")
            parts.append("\n".join(lines))
        elif name == "build_semester_plan":
            lines = [f"**Suggested {terms.short(a.planning_term)} timetable: {len(d['courses'])} courses, "
                     f"{d['total_credits']} credits** (limit {d['credit_cap']}, {d['cap_reason']}).", "",
                     "| Course | Days | Time | Sec | Seats | Why |", "|---|---|---|---|---|---|"]
            lines += [f"| {c['code']} {c['title']}{' *' if c['provisional'] else ''} | {c['days']} | {c['time']} | "
                      f"{c['section']} | {c['seats_left']} | {c['why']} |" for c in d["courses"]]
            if any(c["provisional"] for c in d["courses"]):
                lines.append("\n\\* provisional: needs this term's prerequisite passed.")
            if d["skipped_full_sections"]:
                lines.append(f"- Skipped full sections: {', '.join(d['skipped_full_sections'])}.")
            for x in d["not_scheduled"]:
                lines.append(f"- Not scheduled: {x['code']} ({x['reason']}).")
            lines += [f"- **Note:** {n}" for n in d["notes"] if not n.startswith("Provisional")]
            parts.append("\n".join(lines))
        elif name == "check_prerequisites":
            pre = ", ".join(f"{p['code']} ({p['status']})" for p in d.get("prerequisites", [])) or "none"
            why = f" Reason: {'; '.join(d['reasons'])}." if d.get("reasons") else ""
            parts.append(f"**{d['course']} {d['title']}: {d['status']}.** Prerequisites: {pre}.{why}")
        elif name == "course_info":
            h = d["history"]
            secs = "; ".join(f"sec {s['section']} {s['days']} {s['time']} ({s['seats_left']} seats)"
                             for s in d["sections_next_term"]) or "not offered next term"
            parts.append(
                f"**{d['code']} {d['title']}: {h['pass_rate_pct']}% historical pass rate** "
                f"({h['graded_attempts']} anonymised attempts, average {h['avg_grade_points']} / 5.00).\n"
                f"- Prerequisites: {', '.join(p['code'] for p in d['prerequisites']) or 'none'}; it leads to "
                f"{d['total_downstream_courses']} later courses.\n- Next term: {secs}.")
        elif name == "search_policy":
            if not d:
                parts.append("I could not find a matching rule in the handbook; please ask the registrar.")
            for h in d[:2]:
                parts.append(f"**{h['title']}:** {h['text']}\n*Source: {h['source']}*")
        elif name == "get_transcript":
            lines = ["| Term | Courses and grades | Term GPA | CGPA |", "|---|---|---|---|"]
            for t in d["terms"]:
                cs = ", ".join(f"{c['code']} {c['grade']}" for c in t["courses"])
                lines.append(f"| {terms.short(t['term'])} | {cs} | {t['term_gpa'] or '-'} | {t['cgpa_after'] or '-'} |")
            parts.append("**Your transcript:**\n\n" + "\n".join(lines))
        elif name == "degree_audit":
            lines = [f"**{d['earned_credits']} of {d['required_credits']} credits earned ({d['percent_complete']}%), "
                     f"{d['in_progress_credits']} in progress.**", "",
                     "| Requirement | Earned | In progress | Remaining |", "|---|---|---|---|"]
            lines += [f"| {c['category']} | {c['earned']}/{c['required']} | {c['in_progress']} | {c['remaining']}"
                      f"{' (' + c['note'] + ')' if c['note'] else ''} |" for c in d["categories"]]
            parts.append("\n".join(lines))
        elif name == "plot_chart":
            parts.append(_chart_text(args, d))
    if len(sims) > 1:
        rows = ["| Scenario | Term GPA | CGPA | Standing |", "|---|---|---|---|"]
        for args, r in sims:
            d = r.data
            named = ", ".join(f"{s['grade']} in {s['code']}" for s in d["scenario"] if not s["assumed"])
            if d["assumed_default"]:
                named += f", {d['assumed_default']} in the rest"
            rows.append(f"| {named} | {d['term_gpa']:.2f} | {d['cgpa_before']:.2f} → **{d['cgpa_after']:.2f}** | "
                        f"{d['standing_after']['status']} |")
        best, worst = max(sims, key=lambda x: x[1].data["cgpa_after"]), min(sims, key=lambda x: x[1].data["cgpa_after"])
        gap = best[1].data["cgpa_after"] - worst[1].data["cgpa_after"]
        notes = _fail_notes([x for _, r in sims for x in r.data["scenario"]], results)
        parts.insert(0, f"**The scenarios differ by {gap:.2f} CGPA points.**\n\n" + "\n".join(rows)
                     + ("\n\n" + "\n".join(notes) if notes else ""))
    return "\n\n".join(parts)


class OfflineEngine:
    key = "offline"
    label = "Offline workflow (rules, no LLM)"

    def __init__(self):
        self.router = Router()

    def run(self, question: str, thread_id: str | None = None) -> Iterator[dict]:
        t0 = time.perf_counter()
        yield {"type": "engine", "engine": self.key, "label": self.label}
        intent, calls = self.router.route(question)
        plan = (", ".join(n for n, _ in calls) or intent)
        yield {"type": "plan", "text": f"Router matched intent '{intent}' → {plan}"}
        results = []
        for name, args in calls:
            cid = uuid.uuid4().hex[:8]
            args = {k: v for k, v in args.items() if v not in (None, [], {})}
            yield {"type": "tool_call", "id": cid, "name": name, "args": args,
                   "module": REGISTRY[name].module}
            r = execute(name, args)
            results.append((name, args, r))
            yield {"type": "tool_result", "id": cid, "name": name, "summary": r.summary, "ok": r.ok,
                   "ms": r.ms, "artifact": r.artifact}
        yield {"type": "answer", "text": compose(intent, results)}
        yield {"type": "done", "ms": round((time.perf_counter() - t0) * 1000)}
