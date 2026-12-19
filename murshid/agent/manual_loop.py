"""Module 2: manual tool calling, written out step by step.

Instead of letting a framework run the loop, we:
1. bind the tools to the model (the model sees their JSON schemas);
2. invoke the model and read AIMessage.tool_calls;
3. parse and VALIDATE each call ourselves (known tool? unknown keys? Pydantic types?);
4. execute it and append a ToolMessage with the matching tool_call_id;
5. repeat until the model answers without tool calls, or a step limit is hit.

Validation errors go back to the model as ToolMessages, so it can correct itself.
"""
from __future__ import annotations

import json
import time
from typing import Iterator

from pydantic import ValidationError

from .llm import configured_model, make_model
from .prompts import advisor_system
from .react_agent import message_text
from .session import current_student
from .toolkit import REGISTRY, advisor, execute

MAX_STEPS = 6


def validate_call(call: dict) -> tuple[dict | None, str | None]:
    """Return (clean_args, None) or (None, error message for the model)."""
    spec = REGISTRY.get(call.get("name", ""))
    if spec is None:
        return None, f"Unknown tool '{call.get('name')}'. Valid tools: {', '.join(REGISTRY)}."
    args = call.get("args") or {}
    if not isinstance(args, dict):
        return None, "Arguments must be a JSON object."
    unknown = set(args) - set(spec.schema.model_fields)
    if unknown:
        return None, f"Unknown argument(s) {sorted(unknown)} for {spec.name}; allowed: {list(spec.schema.model_fields)}."
    try:
        return spec.schema.model_validate(args).model_dump(), None
    except ValidationError as e:
        return None, "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())


class ManualLoopEngine:
    key = "manual"

    def __init__(self, model_id: str | None = None):
        from .tools import langchain_tools

        self.model_id = model_id or configured_model()
        model = make_model(self.model_id)
        self.llm = model.bind_tools(langchain_tools(model=None, include_sql=False))
        self.memory: dict[str, list] = {}
        self.label = f"Manual tool-calling loop · bind_tools · {self.model_id}"

    def run(self, question: str, thread_id: str = "default") -> Iterator[dict]:
        from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage

        t0 = time.perf_counter()
        sid = current_student()
        yield {"type": "engine", "engine": self.key, "label": self.label}
        key = f"{sid}:{thread_id}"
        if key not in self.memory:
            self.memory[key] = [SystemMessage(advisor_system(advisor().profile(sid)))]
        messages = self.memory[key]
        messages.append(HumanMessage(question))
        try:
            for step in range(1, MAX_STEPS + 1):
                ai = self.llm.invoke(messages)
                messages.append(ai)
                if not ai.tool_calls:
                    yield {"type": "answer", "text": message_text(ai)}
                    break
                yield {"type": "plan", "text": f"Step {step}: model requested "
                                               f"{', '.join(tc['name'] for tc in ai.tool_calls)}"}
                for tc in ai.tool_calls:
                    spec = REGISTRY.get(tc["name"])
                    yield {"type": "tool_call", "id": tc["id"], "name": tc["name"], "args": tc.get("args", {}),
                           "module": "M2 · manual loop" if spec else "?"}
                    clean, err = validate_call(tc)
                    if err:
                        messages.append(ToolMessage(json.dumps({"error": err}), tool_call_id=tc["id"],
                                                    name=tc["name"], status="error"))
                        yield {"type": "tool_result", "id": tc["id"], "name": tc["name"],
                               "summary": f"rejected by validator: {err}", "ok": False, "ms": 0, "artifact": None}
                        continue
                    r = execute(tc["name"], clean)
                    messages.append(ToolMessage(r.content, tool_call_id=tc["id"], name=tc["name"],
                                                artifact=r.artifact, status="success" if r.ok else "error"))
                    yield {"type": "tool_result", "id": tc["id"], "name": tc["name"], "summary": r.summary,
                           "ok": r.ok, "ms": r.ms, "artifact": r.artifact}
            else:
                yield {"type": "answer", "text": f"Stopped after {MAX_STEPS} steps without a final answer."}
        except Exception as e:
            yield {"type": "error", "text": f"{type(e).__name__}: {e}"}
        yield {"type": "done", "ms": round((time.perf_counter() - t0) * 1000)}
