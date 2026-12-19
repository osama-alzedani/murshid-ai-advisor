"""Tiny retrieval over the policy handbook (BM25 scoring, no dependencies).

Grounding answers in retrieved policy text, with its source line, is what keeps the
agent from inventing regulations.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

from ..config import POLICY_PATH

STOP = set("a an the of to in on for and or is are be by with at as from what how when do does i my me "
           "if can will it this that which there their than then about under over".split())
SYNONYMS = {"probation": "warning", "dismiss": "dismissal", "dismissed": "dismissal", "kicked": "dismissal",
            "expelled": "dismissal", "drop": "withdrawal", "dropping": "withdrawal", "dropped": "withdrawal",
            "withdraw": "withdrawal", "withdrawing": "withdrawal", "class": "course", "classes": "course", "retake": "repeat",
            "repeating": "repeat", "honors": "honours", "honor": "honours", "load": "load", "hours": "credit",
            "fail": "failed", "failing": "failed", "graduate": "graduation", "prereq": "prerequisites",
            "prerequisite": "prerequisites", "cumulative": "gpa", "average": "gpa", "grades": "grading"}


def _stem(w: str) -> str:
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def _tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9+]+", text.lower())
    return [_stem(SYNONYMS.get(w, w)) for w in words if w not in STOP]


@dataclass
class Section:
    title: str
    body: str
    source: str


@lru_cache(maxsize=1)
def sections() -> list[Section]:
    text = POLICY_PATH.read_text(encoding="utf-8")
    out = []
    for block in text.split("\n## ")[1:]:
        title, _, rest = block.partition("\n")
        body, _, source = rest.partition("Source:")
        out.append(Section(title.strip(), " ".join(body.split()), " ".join(source.split())))
    return out


def search(question: str, k: int = 2) -> list[dict]:
    docs = sections()
    toks = [_tokens(d.title + " " + d.title + " " + d.body) for d in docs]
    avg = sum(map(len, toks)) / len(toks)
    df = Counter(t for doc in toks for t in set(doc))
    q = _tokens(question)
    scored = []
    for d, doc in zip(docs, toks):
        tf = Counter(doc)
        s = 0.0
        for t in q:
            if t not in tf:
                continue
            idf = math.log(1 + (len(docs) - df[t] + 0.5) / (df[t] + 0.5))
            s += idf * tf[t] * 2.2 / (tf[t] + 1.2 * (0.25 + 0.75 * len(doc) / avg))
        scored.append((s, d))
    scored.sort(key=lambda x: -x[0])
    return [dict(title=d.title, text=d.body, source=d.source, score=round(s, 2))
            for s, d in scored[:k] if s > 0]
