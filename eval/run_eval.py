"""Evaluate an engine on a fixed question set.

    python -m eval.run_eval --engine offline
    python -m eval.run_eval --engine agent      # needs requirements-llm.txt + MURSHID_MODEL

A question passes when (1) every expected tool was called (for the privacy case: no
tool at all) and (2) the answer contains every expected fact. Numbers are checked
against values computed by the advising core, so an answer with a hallucinated GPA fails.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from murshid.env import load_env, utf8_console  # noqa: E402

utf8_console()
load_env()

from murshid.agent import engines  # noqa: E402
from murshid.agent.session import set_student  # noqa: E402


def run(engine_key: str, which: str = "all", tag: str = "") -> dict:
    qs = [json.loads(line) for line in (ROOT / "eval" / "questions.jsonl").read_text(encoding="utf-8").splitlines()
          if line.strip()]
    if which != "all":
        qs = [q for q in qs if q["set"] == which]
    engine = engines.get(engine_key)
    rows = []
    for q in qs:
        set_student(q["student"])
        t0 = time.perf_counter()
        events = list(engine.run(q["q"], f"eval-{q['id']}"))
        ms = (time.perf_counter() - t0) * 1000
        called = [e["name"] for e in events if e["type"] == "tool_call"]
        answer = " ".join(e["text"] for e in events if e["type"] == "answer")
        tools_ok = (not called) if not q["tools"] else all(t in called for t in q["tools"])
        low = answer.lower()
        facts_ok = all(f.lower() in low for f in q["facts"]) and (
            not q.get("any") or any(a.lower() in low for a in q["any"]))
        rows.append(dict(id=q["id"], set=q["set"], question=q["q"], expected=q["tools"], called=called,
                         tools_ok=tools_ok, facts_ok=facts_ok, passed=tools_ok and facts_ok, ms=round(ms),
                         answer=answer))
        print(f"[{len(rows)}/{len(qs)}] {q['id']} {'PASS' if tools_ok and facts_ok else 'FAIL'} "
              f"tools={called} {ms / 1000:.0f}s", flush=True)
        partial = ROOT / "eval" / f"results_{engine_key}{tag}.partial.json"
        partial.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    summary = {}
    for s in sorted({r["set"] for r in rows}) + ["all"]:
        sel = [r for r in rows if s == "all" or r["set"] == s]
        summary[s] = dict(n=len(sel), passed=sum(r["passed"] for r in sel),
                          tool_accuracy=round(100 * sum(r["tools_ok"] for r in sel) / len(sel), 1),
                          answer_accuracy=round(100 * sum(r["facts_ok"] for r in sel) / len(sel), 1),
                          median_ms=sorted(r["ms"] for r in sel)[len(sel) // 2])
    return dict(engine=engine_key, label=getattr(engine, "label", engine_key), model=os.getenv("MURSHID_MODEL", ""),
                summary=summary, rows=rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default="offline", choices=["offline", "agent", "manual"])
    ap.add_argument("--set", default="all", choices=["all", "core", "paraphrase"])
    ap.add_argument("--tag", default="", help="suffix for the results file, e.g. a model name")
    args = ap.parse_args()
    tag = f"_{args.tag}" if args.tag else ""
    res = run(args.engine, args.set, tag)
    out = ROOT / "eval" / f"results_{args.engine}{tag}.json"
    out.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nEngine: {res['label']}\n")
    print(f"{'id':5} {'pass':5} {'tools':6} {'facts':6} {'ms':>6}  question")
    for r in res["rows"]:
        print(f"{r['id']:5} {'✓' if r['passed'] else '✗':5} {'✓' if r['tools_ok'] else '✗':6} "
              f"{'✓' if r['facts_ok'] else '✗':6} {r['ms']:>6}  {r['question'][:70]}")
    print()
    for s, m in res["summary"].items():
        print(f"{s:11} {m['passed']}/{m['n']} passed · tool accuracy {m['tool_accuracy']}% · "
              f"answer accuracy {m['answer_accuracy']}% · median {m['median_ms']} ms")
    print(f"\nSaved {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
