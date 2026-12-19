"""Murshid — an AI academic-advisor agent built with LangChain.

Package layout
--------------
murshid.core   Pure-Python domain logic (grading, prerequisites, planning, charts).
               No LLM needed; every number the agent reports comes from here.
murshid.agent  The LangChain layer: tools, the create_agent agent, a manual
               tool-calling loop, LCEL chains, a SQL agent and an offline engine.
murshid.web    A Flask chat UI that streams the agent's reasoning trace.
"""

__version__ = "1.0.0"
