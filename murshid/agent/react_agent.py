"""The main LLM agent: LangChain v1 `create_agent` (a ReAct-style loop on LangGraph).

The model decides which tools to call, LangGraph executes them, and the loop repeats
until the model answers. Conversation memory comes from a LangGraph checkpointer,
keyed by thread_id.
"""
from __future__ import annotations

import json
import time
from typing import Iterator

from .llm import configured_model, make_model
from .prompts import advisor_system
from .session import current_student
from .toolkit import REGISTRY, advisor


def message_text(m) -> str:
    """Text of a message whose content may be a string or a list of content blocks."""
    c = m.content
    if isinstance(c, str):
        return c
    out = []
    for part in c or []:
        if isinstance(part, str):
            out.append(part)
        elif isinstance(part, dict) and part.get("type") == "text":
            out.append(part.get("text", ""))
    return "".join(out)


def tool_events(m) -> list[dict]:
    """Translate LangChain messages into UI events."""
    from langchain_core.messages import AIMessage, ToolMessage

    events = []
    if isinstance(m, AIMessage):
        text = message_text(m).strip()
        if m.tool_calls:
            if text:
                events.append({"type": "plan", "text": text})
            for tc in m.tool_calls:
                spec = REGISTRY.get(tc["name"])
                events.append({"type": "tool_call", "id": tc.get("id") or "", "name": tc["name"],
                               "args": tc.get("args", {}),
                               "module": spec.module if spec else "M3 · SQL agent"})
        elif text:
            events.append({"type": "answer", "text": text})
    elif isinstance(m, ToolMessage):
        art = m.artifact if isinstance(m.artifact, dict) else {}
        ok = art.get("ok", getattr(m, "status", "success") != "error")
        summary = art.get("summary") or message_text(m)[:90]
        payload = {k: v for k, v in art.items() if k in ("image", "table", "sql")}
        events.append({"type": "tool_result", "id": m.tool_call_id, "name": m.name, "summary": summary,
                       "ok": ok, "ms": art.get("ms"), "artifact": payload or None})
    return events


class LangChainEngine:
    key = "agent"

    def __init__(self, model_id: str | None = None):
        from langgraph.checkpoint.memory import InMemorySaver

        self.model_id = model_id or configured_model()
        self.model = make_model(self.model_id)
        self.checkpointer = InMemorySaver()
        self._agents: dict[str, object] = {}
        self.label = f"LLM agent · create_agent · {self.model_id}"

    def agent_for(self, sid: str):
        """One compiled agent per student, because the system prompt carries their context."""
        if sid not in self._agents:
            from langchain.agents import create_agent

            from .tools import langchain_tools

            profile = advisor().profile(sid)
            self._agents[sid] = create_agent(model=self.model, tools=langchain_tools(self.model),
                                             system_prompt=advisor_system(profile),
                                             checkpointer=self.checkpointer)
        return self._agents[sid]

    def run(self, question: str, thread_id: str = "default") -> Iterator[dict]:
        t0 = time.perf_counter()
        sid = current_student()
        yield {"type": "engine", "engine": self.key, "label": self.label}
        agent = self.agent_for(sid)
        config = {"configurable": {"thread_id": f"{sid}:{thread_id}"}, "recursion_limit": 24}
        answered = False
        try:
            for chunk in agent.stream({"messages": [{"role": "user", "content": question}]}, config,
                                      stream_mode="updates"):
                for _node, update in (chunk or {}).items():
                    msgs = update.get("messages", []) if isinstance(update, dict) else []
                    for m in msgs if isinstance(msgs, list) else [msgs]:
                        for ev in tool_events(m):
                            answered |= ev["type"] == "answer"
                            yield ev
        except Exception as e:  # network, quota, provider errors: tell the user, keep the app alive
            yield {"type": "error", "text": f"{type(e).__name__}: {e}"}
        if not answered:
            yield {"type": "answer", "text": "I could not complete that request. Please try rephrasing it."}
        yield {"type": "done", "ms": round((time.perf_counter() - t0) * 1000)}


def debug_dump(events) -> str:
    return "\n".join(json.dumps(e, default=str)[:300] for e in events)
