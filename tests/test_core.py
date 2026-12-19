"""Unit tests for the advising core. Run:  python -m unittest discover -s tests -v"""
import sqlite3
import unittest

from murshid.config import Policy
from murshid.core import policy, terms
from murshid.core.advising import Advisor, AdvisingError
from murshid.core.db import connect
from murshid.core.grading import Attempt, gpa, honours, letter_from_points, letter_from_score, rating

A = Advisor()


class Grading(unittest.TestCase):
    def test_letter_boundaries(self):
        cases = {100: "A+", 95: "A+", 94: "A", 90: "A", 89: "B+", 85: "B+", 84: "B", 80: "B", 79: "C+",
                 75: "C+", 74: "C", 70: "C", 69: "D+", 65: "D+", 64: "D", 60: "D", 59: "F", 0: "F"}
        for score, letter in cases.items():
            self.assertEqual(letter_from_score(score), letter, score)

    def test_gpa_weighted_by_credits(self):
        qp, cr, g = gpa([Attempt("X 101", "1446-1", 4, "A+"), Attempt("X 102", "1446-1", 2, "F")])
        self.assertEqual((qp, cr), (22.0, 6))
        self.assertAlmostEqual(g, 22 / 6)

    def test_repeat_policies(self):
        tries = [Attempt("CS 211", "1447-1", 3, "F"), Attempt("CS 211", "1447-2", 3, "B")]
        self.assertAlmostEqual(gpa(tries)[2], 2.5)  # all attempts count
        latest = Policy(repeat_policy="latest_attempt")
        self.assertAlmostEqual(gpa(tries, latest)[2], 4.0)

    def test_in_progress_courses_are_ignored(self):
        self.assertEqual(gpa([Attempt("CS 211", "1448-1", 3, None, "in_progress")])[1], 0)

    def test_rating_and_honours(self):
        self.assertEqual(rating(4.5), "Excellent")
        self.assertEqual(rating(3.74), "Good")
        self.assertEqual(rating(1.99), "Below 2.00")
        self.assertEqual(honours(4.8, False), "First Class Honours")
        self.assertEqual(honours(4.3, False), "Second Class Honours")
        self.assertIsNone(honours(4.9, True))
        self.assertEqual(letter_from_points(2.63), "C")

    def test_terms(self):
        self.assertEqual(terms.label("1448-1"), "First Semester 1448 (Fall 2026)")
        self.assertEqual(terms.next_term("1448-2"), "1449-1")
        self.assertEqual(terms.distance("1446-1", "1449-2"), 7)


class Personas(unittest.TestCase):
    def test_faisal_is_at_risk(self):
        p = A.profile("S-1001")
        self.assertEqual(p["cgpa"], 2.19)
        self.assertEqual(p["earned_credits"], 54)
        self.assertEqual(p["standing"]["status"], "Good standing - at risk")
        self.assertIn("CS 211", p["outstanding_failed_courses"])
        self.assertEqual(p["max_load_next_term"], 19)

    def test_omar_has_two_warnings(self):
        p = A.profile("S-1003")
        self.assertEqual(p["cgpa"], 1.92)
        self.assertEqual(p["standing"]["consecutive_warnings"], 2)
        self.assertEqual(p["max_load_next_term"], 15)

    def test_noura_honours_track(self):
        p = A.profile("S-1002")
        self.assertEqual(p["cgpa"], 4.70)
        self.assertEqual(p["honours_track"], "Second Class Honours")
        self.assertEqual(p["max_load_next_term"], 21)


class Advising(unittest.TestCase):
    def test_prerequisites(self):
        self.assertEqual(A.prereq_status("S-1001", "CS 311")["status"], "not eligible")
        r = A.prereq_status("S-1001", "cs212")
        self.assertTrue(r["provisional"])
        self.assertEqual(r["pending_prerequisites"], ["CS 211"])
        self.assertEqual(A.prereq_status("S-1001", "CS 101")["status"], "already passed")

    def test_eligible_excludes_passed_and_in_progress(self):
        codes = {e["code"] for e in A.eligible_courses("S-1001")["eligible"]}
        self.assertTrue({"CS 212", "CS 241", "CS 341"} <= codes)
        self.assertFalse({"CS 101", "CS 211", "CS 311"} & codes)

    def test_gateway_course(self):
        self.assertEqual(len(A.downstream("CS 211")), 20)

    def test_what_if(self):
        r = A.simulate("S-1001", {"CS 211": "B+"}, default_grade="B")
        self.assertEqual((r["term_gpa"], r["cgpa_after"]), (4.12, 2.51))
        with self.assertRaises(AdvisingError):
            A.simulate("S-1001", {"CS 311": "A"})

    def test_target_gpa(self):
        r = A.required_term_gpa("S-1003", 2.0)
        self.assertEqual(r["required_term_gpa"], 2.63)
        self.assertTrue(r["feasible"])
        self.assertFalse(A.required_term_gpa("S-1003", 3.5)["feasible"])

    def test_graduation_and_delay(self):
        base = A.graduation_estimate("S-1001")
        self.assertEqual(base["expected_graduation_code"], "1450-1")
        fail = A.graduation_estimate("S-1001", ["CS 211"])
        self.assertEqual(fail["expected_graduation_code"], "1450-2")
        self.assertEqual(fail["delay_caused_by_assumed_failures"], 1)
        for term in base["roadmap"]:
            self.assertLessEqual(term["credits"], 19)

    def test_roadmap_respects_prerequisites(self):
        est = A.graduation_estimate("S-1001")
        st = A.student("S-1001")
        done = st.passed_codes | {x.course for x in st.in_progress}
        for term in est["roadmap"]:
            for c in term["courses"]:
                self.assertTrue(all(p in done for p in A.prereqs[c]), f"{c} in {term['term']}")
                self.assertTrue(A.offered_in(c, term["term"]))
            done |= set(term["courses"])

    def test_semester_plan_is_valid(self):
        for sid in ("S-1001", "S-1002", "S-1003"):
            plan = A.semester_plan(sid)
            self.assertLessEqual(plan["total_credits"], plan["credit_cap"])
            rows = [dict(days=c["days"], start_time=c["time"][:5], end_time=c["time"][6:]) for c in plan["courses"]]
            for i, a in enumerate(rows):
                for b in rows[i + 1:]:
                    self.assertFalse(A._clash(a, b), f"{sid}: clash {a} {b}")
            self.assertTrue(all(c["seats_left"] > 0 for c in plan["courses"]))

    def test_course_info_privacy(self):
        info = A.course_info("CS 211")
        self.assertGreater(info["history"]["graded_attempts"], 100)
        self.assertNotIn("student_id", str(info))

    def test_unknown_course(self):
        with self.assertRaises(AdvisingError):
            A.course_info("CS 999")


class Safety(unittest.TestCase):
    def test_database_is_read_only(self):
        with self.assertRaises(sqlite3.OperationalError):
            connect().execute("DELETE FROM enrollments")

    def test_policy_search(self):
        hits = policy.search("What happens after three academic warnings?")
        self.assertEqual(hits[0]["title"], "Dismissal")
        self.assertIn("KKU", hits[0]["source"])


if __name__ == "__main__":
    unittest.main()
