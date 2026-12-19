"""Raw diagnostic of the local LLM endpoint: shows exactly what the model returns at each step.

    python eval/diag_llm.py
"""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from murshid.env import load_env, utf8_console  # noqa: E402

utf8_console()
load_env()

from langchain_core.utils.function_calling import convert_to_openai_tool  # noqa: E402
from openai import OpenAI  # noqa: E402

from murshid.agent.prompts import advisor_system  # noqa: E402
from murshid.agent.session import set_student  # noqa: E402
from murshid.agent.toolkit import advisor, execute  # noqa: E402
from murshid.agent.tools import langchain_tools  # noqa: E402

BASE = os.environ.get("MURSHID_BASE_URL", "http://localhost:1234/v1")
MODEL = os.environ.get("MURSHID_MODEL", "openai:murshid-llm").split(":", 1)[1]
client = OpenAI(base_url=BASE, api_key=os.environ.get("MURSHID_API_KEY", "lm-studio"))
set_student("S-1001")
tools = [convert_to_openai_tool(t) for t in langchain_tools(model=None, include_sql=False)]
QUESTION = "If I get B+ in Data Structures and B in the rest, what will my GPA be?"


def run(label, **extra):
    print(f"\n========== {label} ==========", flush=True)
    messages = [{"role": "system", "content": advisor_system(advisor().profile("S-1001"))},
                {"role": "user", "content": QUESTION}]
    for turn in range(1, 6):
        t0 = time.time()
        r = client.chat.completions.create(model=MODEL, messages=messages, tools=tools, **extra)
        ch = r.choices[0]
        m = ch.message
        raw = m.model_dump()
        reasoning = raw.get("reasoning_content") or raw.get("reasoning") or ""
        print(f"--- turn {turn}: {time.time() - t0:.1f}s finish={ch.finish_reason} usage={r.usage}", flush=True)
        print("content:", repr((m.content or "")[:800]))
        print("reasoning:", repr(str(reasoning)[:600]))
        print("tool_calls:", [(tc.function.name, tc.function.arguments) for tc in (m.tool_calls or [])])
        print("other keys:", sorted(k for k, v in raw.items() if v not in (None, "", [], {})), flush=True)
        if not m.tool_calls:
            return
        messages.append({"role": "assistant", "content": m.content or "",
                         "tool_calls": [tc.model_dump() for tc in m.tool_calls]})
        for tc in m.tool_calls:
            res = execute(tc.function.name, json.loads(tc.function.arguments or "{}"))
            print(f"    executed {tc.function.name}: {res.summary}")
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": res.content})


run("default")
print("\nDIAG_DONE")
