"""Module 3: a natural-language SQL agent over the registrar database.

Guardrails beyond the course lab:
* the SQLite file is opened read-only (mode=ro), so no statement can change data;
* the agent sees only three views with no personal data (catalogue, sections,
  aggregated outcomes with groups under 5 students suppressed);
* the main advisor calls it as a tool, so personal questions never reach SQL.
"""
from __future__ import annotations

import json

from ..core.db import sqlalchemy_engine
from .prompts import SQL_SYSTEM
from .schemas import SQLArgs

SAFE_VIEWS = ["v_course_catalog", "v_sections", "v_course_outcomes"]


def _sqlite_compat() -> None:
    """langchain-community asks every dialect for materialized views; SQLite has none.

    SQLAlchemy 2.1 raises NotImplementedError for that call on SQLite, so answer "none".
    """
    from sqlalchemy.dialects.sqlite.base import SQLiteDialect

    if "get_materialized_view_names" not in SQLiteDialect.__dict__:
        SQLiteDialect.get_materialized_view_names = lambda self, connection, schema=None, **kw: []


def build_sql_agent(model):
    from langchain.agents import create_agent
    from langchain_community.agent_toolkits import SQLDatabaseToolkit
    from langchain_community.utilities import SQLDatabase

    _sqlite_compat()
    db = SQLDatabase(sqlalchemy_engine(), include_tables=SAFE_VIEWS, view_support=True,
                     sample_rows_in_table_info=2)
    toolkit = SQLDatabaseToolkit(db=db, llm=model)
    return create_agent(model, toolkit.get_tools(),
                        system_prompt=SQL_SYSTEM.format(dialect=db.dialect, top_k=10))


def ask(agent, question: str) -> dict:
    """Run the SQL agent and return its answer plus every SQL statement it executed."""
    from langchain_core.messages import AIMessage

    state = agent.invoke({"messages": [{"role": "user", "content": question}]}, {"recursion_limit": 16})
    sql = []
    for m in state["messages"]:
        if isinstance(m, AIMessage):
            for tc in m.tool_calls:
                if tc["name"] == "sql_db_query":
                    sql.append(tc["args"].get("query", ""))
    last = state["messages"][-1]
    content = last.content if isinstance(last.content, str) else " ".join(
        p.get("text", "") for p in last.content if isinstance(p, dict))
    return {"answer": content.strip(), "sql": sql}


def registrar_database_tool(model):
    from langchain_core.tools import StructuredTool

    built: dict = {}

    def ask_registrar_database(question: str):
        try:
            if "agent" not in built:  # build on first use, so a SQL problem never blocks the main agent
                built["agent"] = build_sql_agent(model)
            out = ask(built["agent"], question)
        except Exception as e:  # surface the failure to the main agent instead of crashing
            return json.dumps({"error": f"SQL agent failed: {e}"}), {"summary": "SQL agent error", "ok": False}
        summary = f"{len(out['sql'])} SQL quer{'y' if len(out['sql']) == 1 else 'ies'} · {out['answer'][:60]}"
        return json.dumps(out, ensure_ascii=False), {"summary": summary, "ok": True, "sql": out["sql"]}

    return StructuredTool.from_function(
        func=ask_registrar_database, name="ask_registrar_database", args_schema=SQLArgs,
        response_format="content_and_artifact",
        description=("Answer ad-hoc questions about the course catalogue, next term's sections and seats, and "
                     "anonymised historical course outcomes by querying the registrar database with SQL "
                     "(read-only, no personal records). Use it only when no other tool fits."))
