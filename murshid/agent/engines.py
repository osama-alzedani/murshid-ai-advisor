"""Engine registry: which 'brains' can drive the same toolbox right now."""
from __future__ import annotations

from .llm import configured_model, langchain_available
from .offline import OfflineEngine

_CACHE: dict[str, object] = {}


def available() -> list[dict]:
    llm_ready = langchain_available() and bool(configured_model())
    why = ("" if llm_ready else
           "install requirements-llm.txt and set MURSHID_MODEL" if not langchain_available() else
           "set MURSHID_MODEL (and the provider's API key)")
    return [
        {"key": "agent", "label": "LLM agent (create_agent)", "ready": llm_ready, "why": why},
        {"key": "manual", "label": "Manual loop (bind_tools)", "ready": llm_ready, "why": why},
        {"key": "offline", "label": "Offline workflow (no LLM)", "ready": True, "why": ""},
    ]


def get(key: str):
    if key not in _CACHE:
        if key == "agent":
            from .react_agent import LangChainEngine
            _CACHE[key] = LangChainEngine()
        elif key == "manual":
            from .manual_loop import ManualLoopEngine
            _CACHE[key] = ManualLoopEngine()
        else:
            _CACHE[key] = OfflineEngine()
    return _CACHE[key]


def default_key() -> str:
    return "agent" if available()[0]["ready"] else "offline"
