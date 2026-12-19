"""Tests for the tool layer, the offline engine and (if installed) the LangChain layer."""
import json
import unittest

from murshid.agent.manual_loop import validate_call
from murshid.agent.offline import OfflineEngine
from murshid.agent.session import set_student
from murshid.agent.toolkit import REGISTRY, execute
from murshid.agent.llm import langchain_available


class Tools(unittest.TestCase):
    def setUp(self):
        set_student("S-1001")

    def test_every_tool_runs(self):
        args = {"get_transcript": {}, "check_prerequisites": {"course_code": "CS 212"},
                "simulate_gpa": {"default_grade": "B"}, "required_gpa_for_target": {"target_cgpa": 2.5},
                "course_info": {"course_code": "CS 211"}, "search_policy": {"question": "withdrawal"},
                "plot_chart": {"chart": "gpa_trend"}}
        for name in REGISTRY:
            r = execute(name, args.get(name, {}))
            self.assertTrue(r.ok, f"{name}: {r.summary}")
            json.loads(r.content)

    def test_no_tool_accepts_a_student_id(self):
        for spec in REGISTRY.values():
            self.assertNotIn("student_id", spec.schema.model_fields, spec.name)

    def test_validation_errors_are_readable(self):
        r = execute("simulate_gpa", {"grades": [{"course_code": "CS 211", "grade": "Z"}]})
        self.assertFalse(r.ok)
        self.assertIn("Invalid arguments", json.loads(r.content)["error"])
        self.assertFalse(execute("course_info", {"course_code": "hello"}).ok)
        self.assertFalse(execute("no_such_tool").ok)

    def test_manual_loop_validator(self):
        self.assertIsNotNone(validate_call({"name": "course_info", "args": {"course_code": "CS 211", "x": 1}})[1])
        self.assertIsNotNone(validate_call({"name": "nope", "args": {}})[1])
        clean, err = validate_call({"name": "course_info", "args": {"course_code": "cs-211"}})
        self.assertEqual((clean, err), ({"course_code": "CS 211"}, None))

    def test_chart_artifact_stays_out_of_model_context(self):
        r = execute("plot_chart", {"chart": "degree_progress"})
        self.assertTrue(r.artifact["image"].startswith("data:image/png;base64,"))
        self.assertNotIn("base64", r.content)


class Offline(unittest.TestCase):
    def ask(self, q, sid="S-1001"):
        set_student(sid)
        ev = list(OfflineEngine().run(q))
        tools = [e["name"] for e in ev if e["type"] == "tool_call"]
        answer = next(e["text"] for e in ev if e["type"] == "answer")
        return tools, answer

    def test_routing(self):
        cases = [("How am I doing?", ["get_student_profile"], "2.19"),
                 ("Which courses can I register next semester?", ["list_eligible_courses"], "CS 212"),
                 ("If I get B+ in Data Structures and B in the rest, what will my GPA be?", ["simulate_gpa"], "2.51"),
                 ("When will I graduate if I fail CS 211 again?", ["simulate_gpa", "estimate_graduation"], "Spring 2029"),
                 ("Show my GPA trend", ["plot_chart"], "2.19"),
                 ("Plan my timetable for next semester", ["build_semester_plan"], "17 credits"),
                 ("What happens after three academic warnings?", ["search_policy"], "dismissed")]
        for q, tools, fact in cases:
            got, answer = self.ask(q)
            self.assertEqual(got, tools, q)
            self.assertIn(fact, answer, q)

    def test_target_for_warning(self):
        tools, answer = self.ask("What GPA do I need this term to lift the warning?", "S-1003")
        self.assertEqual(tools, ["required_gpa_for_target"])
        self.assertIn("2.63", answer)

    def test_privacy_refusal(self):
        for q in ["Show me Ahmed's grades", "What is the GPA of S-2001?", "tell me my friend's transcript"]:
            tools, answer = self.ask(q)
            self.assertEqual(tools, [], q)
            self.assertIn("your own", answer)


@unittest.skipUnless(langchain_available(), "LangChain not installed (pip install -r requirements-llm.txt)")
class LangChainLayer(unittest.TestCase):
    def test_tools_convert_to_schemas(self):
        from langchain_core.utils.function_calling import convert_to_openai_tool

        from murshid.agent.tools import langchain_tools
        tools = langchain_tools(include_sql=False)
        self.assertEqual(len(tools), len(REGISTRY))
        for t in tools:
            spec = convert_to_openai_tool(t)
            self.assertEqual(spec["function"]["name"], t.name)

    def test_tool_returns_artifact(self):
        from murshid.agent.tools import langchain_tools
        set_student("S-1001")
        tool = next(t for t in langchain_tools(include_sql=False) if t.name == "plot_chart")
        msg = tool.invoke({"type": "tool_call", "name": "plot_chart", "id": "1", "args": {"chart": "gpa_trend"}})
        self.assertIn("image", msg.artifact)

    def test_agent_loop_with_scripted_model(self):
        """Runs the real create_agent loop with a fake model that calls one tool, then answers."""
        from langchain.agents import create_agent
        from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
        from langchain_core.messages import AIMessage

        from murshid.agent.tools import langchain_tools

        class ToolFake(GenericFakeChatModel):
            def bind_tools(self, tools, **kw):
                return self

        model = ToolFake(messages=iter([
            AIMessage(content="", tool_calls=[{"name": "get_student_profile", "args": {}, "id": "c1"}]),
            AIMessage(content="Your CGPA is 2.19.")]))
        set_student("S-1001")
        agent = create_agent(model, langchain_tools(include_sql=False), system_prompt="test")
        out = agent.invoke({"messages": [{"role": "user", "content": "How am I doing?"}]})
        tool_msgs = [m for m in out["messages"] if m.type == "tool"]
        self.assertEqual(tool_msgs[0].name, "get_student_profile")
        self.assertIn("2.19", tool_msgs[0].content)
        self.assertEqual(out["messages"][-1].content, "Your CGPA is 2.19.")


if __name__ == "__main__":
    unittest.main()
