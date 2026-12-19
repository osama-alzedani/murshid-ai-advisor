"""Module 3, course style: natural-language charts with LangChain's pandas DataFrame agent.

Murshid's web app uses spec-driven charts (the plot_chart tool) because this agent
executes Python code written by the LLM. Keep it to anonymised data and, for real use,
run it inside a sandbox.

    pip install langchain-experimental pandas
    python -m murshid.agent.viz_agent "Plot the pass rate of CS 211 by term and save it as cs211.png"
"""
from __future__ import annotations

import sys


def outcomes_frame():
    """Anonymised course outcomes (groups under 5 students are already suppressed)."""
    import pandas as pd

    from ..core.db import readonly_sqlite
    return pd.read_sql_query("SELECT * FROM v_course_outcomes", readonly_sqlite())


def build(model=None):
    from langchain_experimental.agents.agent_toolkits import create_pandas_dataframe_agent

    from .llm import make_model
    return create_pandas_dataframe_agent(model or make_model(), outcomes_frame(), agent_type="tool-calling",
                                         allow_dangerous_code=True, verbose=True)


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Plot the pass rate of CS 211 by term and save it as cs211.png"
    print(build().invoke({"input": question})["output"])
