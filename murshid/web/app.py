"""Flask web UI. Streams agent events (plan, tool calls, results, answer) as SSE.

Run:  python run.py   then open http://127.0.0.1:5000
"""
from __future__ import annotations

import json
import os
import traceback

from flask import Flask, Response, jsonify, render_template, request, stream_with_context

from ..agent import engines
from ..agent.session import set_student
from ..agent.toolkit import advisor, tool_catalog
from ..config import CURRENT_TERM, PLANNING_TERM
from ..core import terms

SUGGESTIONS = {
    "S-1001": ["How am I doing?", "Which courses can I register next semester?",
               "If I get B+ in Data Structures and B in the rest, what will my GPA be? And what if I fail it again?",
               "When will I graduate if I fail CS 211 again?", "Show my GPA trend",
               "Plan my timetable for next semester", "Show me Ahmed's grades"],
    "S-1002": ["What do I need for first class honours?", "Plan my timetable for next semester",
               "When will I graduate?", "Show my degree progress"],
    "S-1003": ["How am I doing?", "What GPA do I need this term to lift the warning?",
               "What happens after three academic warnings?", "Show my GPA trend",
               "Plan my timetable for next semester"],
}

app = Flask(__name__)


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/meta")
def meta():
    return jsonify(
        engines=engines.available(), default_engine=engines.default_key(),
        students=advisor().demo_students(), suggestions=SUGGESTIONS, tools=tool_catalog(),
        current_term=terms.label(CURRENT_TERM), planning_term=terms.label(PLANNING_TERM))


@app.get("/api/student/<sid>")
def student(sid: str):
    try:
        p = advisor().profile(sid)
    except Exception as e:  # noqa: BLE001
        return jsonify(error=str(e)), 404
    return jsonify(p)


@app.post("/api/chat")
def chat():
    body = request.get_json(force=True)
    question = (body.get("message") or "").strip()[:2000]
    sid = body.get("student_id") or "S-1001"
    engine_key = body.get("engine") or engines.default_key()
    thread = body.get("thread_id") or "default"

    def stream():
        set_student(sid)
        try:
            engine = engines.get(engine_key)
            for ev in engine.run(question, thread):
                yield f"data: {json.dumps(ev, default=str)}\n\n"
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            yield f"data: {json.dumps({'type': 'error', 'text': f'{type(e).__name__}: {e}'})}\n\n"
            yield f"data: {json.dumps({'type': 'done', 'ms': 0})}\n\n"

    return Response(stream_with_context(stream()), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/note")
def note():
    body = request.get_json(force=True)
    sid = body.get("student_id") or "S-1001"
    engine_key = body.get("engine") or "offline"
    try:
        if engine_key != "offline" and engines.available()[0]["ready"]:
            from ..agent.chains import advising_note_chain
            from ..agent.llm import make_model
            text = advising_note_chain(make_model()).invoke(sid)
            how = "LCEL chain: RunnableParallel(tools) | prompt | model | StrOutputParser"
        else:
            from ..agent.chains import offline_note
            text = offline_note(sid)
            how = "Offline template (no LLM)"
    except Exception as e:  # noqa: BLE001
        return jsonify(error=f"{type(e).__name__}: {e}"), 500
    return jsonify(note=text, how=how)


def main():
    port = int(os.getenv("PORT", "5000"))
    print(f"\n  Murshid is running:  http://127.0.0.1:{port}\n  Engines: " +
          ", ".join(f"{e['key']}={'ready' if e['ready'] else 'off (' + e['why'] + ')'}" for e in engines.available()))
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
