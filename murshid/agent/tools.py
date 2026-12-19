"""LangChain tool wrappers (Module 1: tool calling).

Each tool is a StructuredTool built from the shared registry: the Pydantic schema
becomes the JSON Schema the model sees, the docstring becomes the description,
and response_format="content_and_artifact" keeps chart images and tables out of
the model's context while still delivering them to the UI via ToolMessage.artifact.
"""
from __future__ import annotations

from .toolkit import REGISTRY, execute


def _wrap(name: str):
    def run(**kwargs):
        r = execute(name, kwargs)
        artifact = {"summary": r.summary, "ok": r.ok, "ms": r.ms, **(r.artifact or {})}
        return r.content, artifact
    run.__name__ = name
    return run


def langchain_tools(model=None, include_sql: bool = True) -> list:
    from langchain_core.tools import StructuredTool

    tools = [StructuredTool.from_function(func=_wrap(s.name), name=s.name, description=s.description,
                                          args_schema=s.schema, response_format="content_and_artifact")
             for s in REGISTRY.values()]
    if include_sql and model is not None:
        try:
            from .sql_agent import registrar_database_tool
            tools.append(registrar_database_tool(model))
        except Exception as e:  # e.g. langchain-community / SQLAlchemy missing: run without the SQL tool
            print(f"[murshid] SQL agent disabled: {type(e).__name__}: {e}")
    return tools
