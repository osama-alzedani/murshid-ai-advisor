"""Ask one question through an engine and print every event (quick end-to-end check).

    python -m eval.smoke --engine agent "How am I doing?"
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from murshid.env import load_env, utf8_console  # noqa: E402

utf8_console()
load_env()
from murshid.agent import engines  # noqa: E402
from murshid.agent.session import set_student  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--engine", default="agent", choices=["agent", "manual", "offline"])
ap.add_argument("--student", default="S-1001")
ap.add_argument("question", nargs="*")
a = ap.parse_args()
q = " ".join(a.question) or "If I get B+ in Data Structures and B in the rest, what will my GPA be?"
set_student(a.student)
t0 = time.time()
for ev in engines.get(a.engine).run(q, "smoke"):
    if ev.get("artifact") and "image" in ev["artifact"]:
        ev = {**ev, "artifact": {"image": "<png>"}}
    print(json.dumps(ev, ensure_ascii=False)[:600])
print(f"done in {time.time() - t0:.1f}s")
