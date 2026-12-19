"""Chat-model factory (any provider LangChain supports)."""
from __future__ import annotations

import os

from ..config import MODEL_ID

EXAMPLES = ("openai:gpt-5.5", "google_genai:gemini-3.6-flash", "ollama:qwen3:8b",
            "anthropic:claude-sonnet-5")


def langchain_available() -> bool:
    try:
        import langchain  # noqa: F401
        import langgraph  # noqa: F401
        return True
    except ImportError:
        return False


def configured_model() -> str:
    return os.getenv("MURSHID_MODEL", MODEL_ID)


def make_model(model_id: str | None = None):
    """Return a LangChain chat model from a 'provider:model' string."""
    from langchain.chat_models import init_chat_model

    mid = model_id or configured_model()
    if not mid:
        raise RuntimeError("No model configured. Set MURSHID_MODEL, for example one of: " + ", ".join(EXAMPLES))
    kwargs = {}
    # Some reasoning models reject a temperature argument, so it is only sent when set explicitly.
    if os.getenv("MURSHID_TEMPERATURE"):
        kwargs["temperature"] = float(os.environ["MURSHID_TEMPERATURE"])
    # A local OpenAI-compatible server such as LM Studio (http://localhost:1234/v1):
    # MURSHID_MODEL=openai:<model id>, MURSHID_BASE_URL=..., MURSHID_API_KEY=anything
    if os.getenv("MURSHID_BASE_URL"):
        kwargs["base_url"] = os.environ["MURSHID_BASE_URL"]
        kwargs["api_key"] = os.getenv("MURSHID_API_KEY", "not-needed")
        if mid.startswith("openai:"):
            kwargs["use_responses_api"] = False  # local servers speak Chat Completions
    return init_chat_model(mid, **kwargs)
