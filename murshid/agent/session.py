"""Which student is signed in.

Tools never accept a student ID from the model: they read it from the session.
That makes it impossible for a prompt to talk the agent into reading another
student's records (least privilege, and the PDPL purpose-limitation principle).
"""
from __future__ import annotations

import contextvars

from ..config import DEFAULT_STUDENT

_active: contextvars.ContextVar[str | None] = contextvars.ContextVar("murshid_student", default=None)
_fallback = {"sid": DEFAULT_STUDENT}


def set_student(sid: str) -> None:
    _active.set(sid)
    _fallback["sid"] = sid  # tools may run in worker threads without the context


def current_student() -> str:
    return _active.get() or _fallback["sid"]
