"""Hijri academic terms, e.g. "1448-1" = First Semester 1448 (Fall 2026)."""
from __future__ import annotations


def parse(code: str) -> tuple[int, int]:
    year, sem = code.split("-")
    return int(year), int(sem)


def label(code: str) -> str:
    year, sem = parse(code)
    greg = year - 1446 + 2024 + (1 if sem == 2 else 0)
    season = "Fall" if sem == 1 else "Spring"
    ordinal = "First" if sem == 1 else "Second"
    return f"{ordinal} Semester {year} ({season} {greg})"


def short(code: str) -> str:
    year, sem = parse(code)
    greg = year - 1446 + 2024 + (1 if sem == 2 else 0)
    return f"{'Fall' if sem == 1 else 'Spring'} {greg}"


def next_term(code: str) -> str:
    year, sem = parse(code)
    return f"{year}-2" if sem == 1 else f"{year + 1}-1"


def add(code: str, n: int) -> str:
    for _ in range(n):
        code = next_term(code)
    return code


def span(start: str, end: str) -> list[str]:
    """Inclusive list of regular terms from start to end."""
    out, t = [], start
    while True:
        out.append(t)
        if t == end:
            return out
        t = next_term(t)
        if len(out) > 60:
            raise ValueError(f"bad term range {start}..{end}")


def index(code: str) -> int:
    year, sem = parse(code)
    return year * 2 + (sem - 1)


def distance(a: str, b: str) -> int:
    """Number of terms from a to b (b later -> positive)."""
    return index(b) - index(a)


def semester_of(code: str) -> int:
    return parse(code)[1]
