"""Build the synthetic registrar database (data/registrar.db).

Run:  python -m murshid.data.seed

Everything here is synthetic: ~500 simulated students give realistic course
statistics, and three hand-written demo students tell the stories used in the
live demo. No real student data is involved.
"""
from __future__ import annotations

import random
import sqlite3
from pathlib import Path

from ..config import CURRENT_TERM, DB_PATH, PLANNING_TERM, POLICY
from ..core import terms
from ..core.grading import letter_from_score
from .catalog import COURSES, ELECTIVE_COUNTS, REQUIREMENTS

SEED = 1448
COURSE = {c[0]: dict(code=c[0], title=c[1], credits=c[2], level=c[3], category=c[4],
                     prereqs=c[5], offered=c[6], difficulty=c[7], description=c[8])
          for c in COURSES}

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE terms(
    code TEXT PRIMARY KEY, label TEXT NOT NULL, status TEXT NOT NULL  -- completed | current | planning
);
CREATE TABLE courses(
    code TEXT PRIMARY KEY, title TEXT NOT NULL, credits INTEGER NOT NULL, level INTEGER NOT NULL,
    category TEXT NOT NULL, offered TEXT NOT NULL, description TEXT
);
CREATE TABLE prerequisites(
    course_code TEXT NOT NULL REFERENCES courses(code),
    prereq_code TEXT NOT NULL REFERENCES courses(code),
    PRIMARY KEY(course_code, prereq_code)
);
CREATE TABLE students(
    student_id TEXT PRIMARY KEY, name TEXT NOT NULL, program TEXT NOT NULL,
    admit_term TEXT NOT NULL, advisor TEXT NOT NULL, is_demo INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE enrollments(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id TEXT NOT NULL REFERENCES students(student_id),
    course_code TEXT NOT NULL REFERENCES courses(code),
    term_code TEXT NOT NULL REFERENCES terms(code),
    score REAL, grade TEXT, status TEXT NOT NULL  -- completed | in_progress
);
CREATE INDEX ix_enr_student ON enrollments(student_id);
CREATE INDEX ix_enr_course ON enrollments(course_code, term_code);
CREATE TABLE sections(
    term_code TEXT NOT NULL, course_code TEXT NOT NULL REFERENCES courses(code), section TEXT NOT NULL,
    instructor TEXT NOT NULL, days TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL,
    room TEXT NOT NULL, capacity INTEGER NOT NULL, enrolled INTEGER NOT NULL,
    PRIMARY KEY(term_code, course_code, section)
);

-- Views exposed to the natural-language SQL agent. They contain no personal data:
-- outcomes are aggregated and groups with fewer than 5 students are suppressed.
CREATE VIEW v_course_catalog AS
SELECT c.code, c.title, c.credits, c.level, c.category, c.offered,
       COALESCE(group_concat(p.prereq_code, ', '), '') AS prerequisites, c.description
FROM courses c LEFT JOIN prerequisites p ON p.course_code = c.code
GROUP BY c.code;

CREATE VIEW v_sections AS
SELECT s.term_code, s.course_code, c.title, s.section, s.instructor, s.days,
       s.start_time, s.end_time, s.room, s.capacity, s.enrolled,
       s.capacity - s.enrolled AS seats_left
FROM sections s JOIN courses c ON c.code = s.course_code;

CREATE VIEW v_course_outcomes AS
SELECT e.course_code, e.term_code, COUNT(*) AS students,
       SUM(e.grade <> 'F') AS passed, SUM(e.grade = 'F') AS failed,
       ROUND(100.0 * SUM(e.grade <> 'F') / COUNT(*), 1) AS pass_rate_pct,
       ROUND(AVG(CASE e.grade WHEN 'A+' THEN 5.0 WHEN 'A' THEN 4.75 WHEN 'B+' THEN 4.5
                 WHEN 'B' THEN 4.0 WHEN 'C+' THEN 3.5 WHEN 'C' THEN 3.0 WHEN 'D+' THEN 2.5
                 WHEN 'D' THEN 2.0 ELSE 1.0 END), 2) AS avg_grade_points,
       SUM(e.grade IN ('A+','A')) AS a_grades, SUM(e.grade IN ('B+','B')) AS b_grades,
       SUM(e.grade IN ('C+','C')) AS c_grades, SUM(e.grade IN ('D+','D')) AS d_grades
FROM enrollments e
WHERE e.status = 'completed'
GROUP BY e.course_code, e.term_code
HAVING COUNT(*) >= 5;
"""

FIRST = ["Abdullah", "Mohammed", "Faisal", "Saad", "Khalid", "Turki", "Nawaf", "Fahad", "Omar",
         "Yousef", "Majed", "Rakan", "Ziyad", "Hamad", "Sultan", "Bandar", "Nasser", "Ali",
         "Noura", "Sara", "Reem", "Lama", "Haya", "Joud", "Shahad", "Raghad", "Maha", "Amal",
         "Danah", "Wejdan", "Lina", "Hessa"]
FAMILY = ["Al-Asiri", "Al-Qahtani", "Al-Shahrani", "Al-Ghamdi", "Al-Zahrani", "Al-Omari",
          "Al-Harbi", "Al-Otaibi", "Al-Shehri", "Al-Malki", "Al-Dosari", "Al-Mutairi",
          "Al-Qarni", "Al-Amri", "Al-Faifi", "Al-Alyani"]
ADVISORS = ["Dr. Salem Al-Qarni", "Dr. Huda Al-Amri", "Dr. Majed Al-Faifi", "Dr. Lamia Al-Shehri"]
INSTRUCTORS = ["Dr. Ahmed Al-Malki", "Dr. Sultan Al-Alyani", "Dr. Reem Al-Otaibi", "Dr. Yasser Al-Harbi",
               "Dr. Nada Al-Zahrani", "Dr. Fahd Al-Dosari", "Dr. Ohood Al-Mutairi", "Dr. Hatem Al-Omari",
               "Dr. Amal Al-Ghamdi", "Dr. Waleed Al-Shahrani"]

SLOTS = [  # (days, start, end)
    ("Sun Tue Thu", "08:00", "08:50"), ("Sun Tue Thu", "09:00", "09:50"),
    ("Sun Tue Thu", "10:00", "10:50"), ("Sun Tue Thu", "11:00", "11:50"),
    ("Sun Tue Thu", "13:00", "13:50"), ("Mon Wed", "08:00", "09:15"),
    ("Mon Wed", "09:30", "10:45"), ("Mon Wed", "11:00", "12:15"), ("Mon Wed", "13:00", "14:15"),
]

# ---------------------------------------------------------------------------
# Hand-written demo students: (course, term, score or None if in progress)
# ---------------------------------------------------------------------------
DEMO_STUDENTS = {
    "S-1001": dict(
        name="Faisal Al-Asiri", admit="1446-1", advisor="Dr. Salem Al-Qarni",
        story="Failed Data Structures last term; GPA 2.19, just above the warning line.",
        records=[
            ("ENG 101", "1446-1", 67), ("ARAB 101", "1446-1", 82), ("ISLM 101", "1446-1", 83),
            ("MATH 101", "1446-1", 62), ("CS 101", "1446-1", 72), ("CS 111", "1446-1", 66),
            ("ENG 102", "1446-2", 66), ("MATH 102", "1446-2", 48), ("MATH 151", "1446-2", 61),
            ("PHYS 101", "1446-2", 63), ("CS 112", "1446-2", 61),
            ("MATH 102", "1447-1", 67), ("ISLM 102", "1447-1", 71), ("CS 221", "1447-1", 62),
            ("CS 231", "1447-1", 63), ("ARAB 102", "1447-1", 73),
            ("CS 211", "1447-2", 44), ("MATH 201", "1447-2", 52), ("STAT 201", "1447-2", 61),
            ("CS 261", "1447-2", 60), ("ISLM 103", "1447-2", 62),
            ("CS 211", "1448-1", None), ("MATH 201", "1448-1", None), ("CS 362", "1448-1", None),
            ("CS 391", "1448-1", None), ("ISLM 104", "1448-1", None),
        ]),
    "S-1002": dict(
        name="Noura Al-Qahtani", admit="1446-1", advisor="Dr. Huda Al-Amri",
        story="Top of the cohort with a 4.70 GPA, chasing First Class Honours (4.75).",
        records=[
            ("ENG 101", "1446-1", 92), ("ARAB 101", "1446-1", 96), ("ISLM 101", "1446-1", 98),
            ("MATH 101", "1446-1", 87), ("CS 101", "1446-1", 97), ("CS 111", "1446-1", 95),
            ("ENG 102", "1446-2", 96), ("MATH 102", "1446-2", 83), ("MATH 151", "1446-2", 95),
            ("PHYS 101", "1446-2", 86), ("CS 112", "1446-2", 97),
            ("ISLM 102", "1447-1", 99), ("MATH 201", "1447-1", 84), ("STAT 201", "1447-1", 90),
            ("CS 211", "1447-1", 94), ("CS 221", "1447-1", 88), ("CS 231", "1447-1", 97),
            ("ARAB 102", "1447-2", 95), ("CS 212", "1447-2", 89), ("CS 241", "1447-2", 98),
            ("CS 251", "1447-2", 88), ("CS 261", "1447-2", 96), ("CS 271", "1447-2", 82),
            ("ISLM 103", "1448-1", None), ("CS 311", "1448-1", None), ("CS 321", "1448-1", None),
            ("CS 331", "1448-1", None), ("CS 341", "1448-1", None), ("CS 362", "1448-1", None),
        ]),
    "S-1003": dict(
        name="Omar Al-Shahrani", admit="1444-1", advisor="Dr. Majed Al-Faifi",
        story="Two consecutive academic warnings; a third means dismissal.",
        records=[
            ("ENG 101", "1444-1", 72), ("ARAB 101", "1444-1", 72), ("ISLM 101", "1444-1", 73),
            ("MATH 101", "1444-1", 61), ("CS 101", "1444-1", 71), ("CS 111", "1444-1", 65),
            ("ENG 102", "1444-2", 66), ("MATH 102", "1444-2", 50), ("MATH 151", "1444-2", 61),
            ("PHYS 101", "1444-2", 60), ("CS 112", "1444-2", 65),
            ("MATH 102", "1445-1", 62), ("CS 211", "1445-1", 48), ("CS 221", "1445-1", 61),
            ("CS 231", "1445-1", 66), ("ISLM 102", "1445-1", 67),
            ("CS 211", "1445-2", 60), ("STAT 201", "1445-2", 52), ("MATH 201", "1445-2", 60),
            ("CS 261", "1445-2", 66), ("ARAB 102", "1445-2", 66),
            ("CS 212", "1446-1", 45), ("STAT 201", "1446-1", 61), ("CS 241", "1446-1", 63),
            ("CS 251", "1446-1", 60), ("ISLM 103", "1446-1", 62),
            ("CS 212", "1446-2", 61), ("CS 271", "1446-2", 50), ("CS 331", "1446-2", 62),
            ("CS 362", "1446-2", 62), ("ISLM 104", "1446-2", 66),
            ("CS 271", "1447-1", 47), ("CS 311", "1447-1", 44), ("CS 321", "1447-1", 52),
            ("CS 341", "1447-1", 60), ("CS 391", "1447-1", 61),
            ("CS 271", "1447-2", 61), ("CS 311", "1447-2", 55), ("CS 321", "1447-2", 62),
            ("CS 381", "1447-2", 50), ("CS 431", "1447-2", 60),
            ("CS 311", "1448-1", None), ("CS 361", "1448-1", None), ("CS 411", "1448-1", None),
            ("CS 444", "1448-1", None), ("BUS 101", "1448-1", None),
        ]),
}


def offered_in(code: str, term: str) -> bool:
    off = COURSE[code]["offered"]
    return off == "both" or off == str(terms.semester_of(term))


def _simulate_cohort(rng: random.Random, first_term: str) -> list[tuple]:
    """Simulate ~500 students; returns rows for students and enrollments."""
    students, enrollments = [], []
    admit_terms = [t for t in terms.span(first_term, CURRENT_TERM)]
    sid = 2000
    required = [c for c, v in COURSE.items() if v["category"] not in ELECTIVE_COUNTS]
    for admit in admit_terms:
        cohort = rng.randint(45, 60) if terms.semester_of(admit) == 1 else rng.randint(8, 14)
        for _ in range(cohort):
            sid += 1
            student_id = f"S-{sid}"
            name = f"{rng.choice(FIRST)} {rng.choice(FAMILY)}"
            students.append((student_id, name, "BSc Computer Science", admit, rng.choice(ADVISORS), 0))
            ability = rng.gauss(0, 1)
            passed: set[str] = set()
            elective_taken = {k: 0 for k in ELECTIVE_COUNTS}
            qp = cr = 0.0
            warnings = 0
            for term in terms.span(admit, CURRENT_TERM):
                cgpa = qp / cr if cr else 3.0
                load_cap = 15 if cgpa < POLICY.warning_threshold else rng.choice([15, 16, 17, 18, 18])
                candidates = []
                for code, c in COURSE.items():
                    if code in passed or not offered_in(code, term):
                        continue
                    if not all(p in passed for p in c["prereqs"]):
                        continue
                    if code == "CS 491" and sum(COURSE[p]["credits"] for p in passed) < POLICY.senior_standing_credits:
                        continue
                    if c["category"] in ELECTIVE_COUNTS and elective_taken[c["category"]] >= ELECTIVE_COUNTS[c["category"]]:
                        continue
                    candidates.append(code)
                rng.shuffle(candidates)
                candidates.sort(key=lambda k: (COURSE[k]["category"] in ELECTIVE_COUNTS, COURSE[k]["level"]))
                load, chosen = 0, []
                for code in candidates:
                    if load + COURSE[code]["credits"] <= load_cap:
                        chosen.append(code)
                        load += COURSE[code]["credits"]
                if not chosen:
                    continue
                term_effect = rng.gauss(0, 3)
                for code in chosen:
                    c = COURSE[code]
                    if c["category"] in ELECTIVE_COUNTS:
                        elective_taken[c["category"]] += 1
                    if term == CURRENT_TERM:
                        enrollments.append((student_id, code, term, None, None, "in_progress"))
                        continue
                    score = 74 + 8.5 * ability + c["difficulty"] + term_effect + rng.gauss(0, 8)
                    score = max(15.0, min(100.0, round(score)))
                    grade = letter_from_score(score)
                    enrollments.append((student_id, code, term, score, grade, "completed"))
                    qp += c["credits"] * POLICY.grade_points[grade]
                    cr += c["credits"]
                    if grade != "F":
                        passed.add(code)
                    elif c["category"] in ELECTIVE_COUNTS:
                        elective_taken[c["category"]] -= 1
                if term != CURRENT_TERM:
                    warnings = warnings + 1 if qp / cr < POLICY.warning_threshold else 0
                    if warnings >= POLICY.max_consecutive_warnings:
                        break  # dismissed
                if all(r in passed for r in required) and all(
                        elective_taken[k] >= n for k, n in ELECTIVE_COUNTS.items()):
                    break  # graduated
    return students, enrollments


def _sections(rng: random.Random, term: str, demand: dict[str, int]) -> list[tuple]:
    """Sections with realistic seat counts: the current term is nearly full,
    the planning term has just opened for registration."""
    rows = []
    for code, c in COURSE.items():
        if not offered_in(code, term):
            continue
        n = 3 if c["level"] <= 2 else 2 if c["level"] <= 5 else 2 if c["category"] == "Free Elective" else 1
        slots = rng.sample(SLOTS, n)
        for i, (days, start, end) in enumerate(slots, start=1):
            cap = rng.choice([30, 35, 40])
            if term == PLANNING_TERM:
                enrolled = rng.randint(int(cap * 0.2), int(cap * 0.8))
            else:
                enrolled = min(cap, max(8, int(demand.get(code, 10) / n) + rng.randint(0, 6)))
            rows.append((term, code, f"{i:02d}", rng.choice(INSTRUCTORS), days, start, end,
                         f"B{rng.randint(1, 6)}-{rng.randint(101, 240)}", cap, enrolled))
    return rows


def build(db_path: Path = DB_PATH, verbose: bool = True) -> Path:
    rng = random.Random(SEED)
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA)

    first_term = "1443-1"
    all_terms = terms.span(first_term, PLANNING_TERM)
    for t in all_terms:
        status = "current" if t == CURRENT_TERM else "planning" if t == PLANNING_TERM else "completed"
        con.execute("INSERT INTO terms VALUES (?,?,?)", (t, terms.label(t), status))
    for c in COURSE.values():
        con.execute("INSERT INTO courses VALUES (?,?,?,?,?,?,?)",
                    (c["code"], c["title"], c["credits"], c["level"], c["category"], c["offered"], c["description"]))
        for p in c["prereqs"]:
            con.execute("INSERT INTO prerequisites VALUES (?,?)", (c["code"], p))

    students, enrollments = _simulate_cohort(rng, first_term)
    for sid, d in DEMO_STUDENTS.items():
        students.append((sid, d["name"], "BSc Computer Science", d["admit"], d["advisor"], 1))
        for code, term, score in d["records"]:
            if score is None:
                enrollments.append((sid, code, term, None, None, "in_progress"))
            else:
                enrollments.append((sid, code, term, score, letter_from_score(score), "completed"))
    con.executemany("INSERT INTO students VALUES (?,?,?,?,?,?)", students)
    con.executemany(
        "INSERT INTO enrollments(student_id, course_code, term_code, score, grade, status) VALUES (?,?,?,?,?,?)",
        enrollments)

    demand_now: dict[str, int] = {}
    for e in enrollments:
        if e[2] == CURRENT_TERM:
            demand_now[e[1]] = demand_now.get(e[1], 0) + 1
    rows = _sections(rng, CURRENT_TERM, demand_now) + _sections(rng, PLANNING_TERM, demand_now)
    # Make the first section of Algorithms full next term, so the planner must route around it.
    rows = [r[:9] + (r[8],) if (r[0] == PLANNING_TERM and r[1] == "CS 212" and r[2] == "01") else r for r in rows]
    con.executemany("INSERT INTO sections VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    con.commit()
    con.close()
    if verbose:
        print(f"Built {db_path} with {len(students)} students, {len(enrollments)} enrollments, "
              f"{len(rows)} sections, {len(COURSE)} courses ({sum(REQUIREMENTS.values())} credit plan).")
    return db_path


if __name__ == "__main__":
    build()
