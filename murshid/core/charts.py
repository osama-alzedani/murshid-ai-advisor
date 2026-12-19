"""Charts rendered with matplotlib and returned as PNG bytes.

The agent never draws free-form code: each chart type is a safe, reviewed
function, and the LLM only chooses which one to call (spec-driven visualisation).
"""
from __future__ import annotations

import io
import logging

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)

BG, PANEL, TEXT, MUTED, GRID = "#0B1020", "#111830", "#E8ECF4", "#8C97AD", "#1E2A44"
TEAL, VIOLET, AMBER, RED, SLATE = "#35E0C2", "#9B7BFF", "#FFB454", "#FF6B6B", "#3A4763"
LETTERS = ["A+", "A", "B+", "B", "C+", "C", "D+", "D", "F"]


def _font() -> str:
    names = {f.name for f in font_manager.fontManager.ttflist}
    for cand in ("Poppins", "Inter", "Segoe UI", "Helvetica Neue", "Arial", "DejaVu Sans"):
        if cand in names:
            return cand
    return "DejaVu Sans"


def _style():
    plt.rcParams.update({
        "font.family": _font(), "font.size": 11, "axes.facecolor": BG, "figure.facecolor": BG,
        "axes.edgecolor": GRID, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
        "text.color": TEXT, "axes.titlecolor": TEXT, "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    })


def _png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=160, bbox_inches="tight", facecolor=BG)
    plt.close(fig)
    return buf.getvalue()


def _title(ax, title: str, subtitle: str = ""):
    ax.set_title(title, loc="left", fontsize=15, fontweight="bold", pad=26 if subtitle else 12)
    if subtitle:
        ax.text(0, 1.025, subtitle, transform=ax.transAxes, fontsize=10.5, color=MUTED, va="bottom")


def gpa_trend(history: list[dict], name: str, threshold: float = 2.0) -> bytes:
    _style()
    fig, ax = plt.subplots(figsize=(9, 4.6))
    xs = list(range(len(history)))
    labels = [h["label"] for h in history]
    term = [h["term_gpa"] for h in history]
    cum = [h["cgpa"] for h in history]
    colors = [TEAL if g >= threshold else RED for g in term]
    ax.bar(xs, term, width=0.55, color=colors, alpha=0.35, label="Term GPA", zorder=2)
    for x, g in zip(xs, term):
        ax.text(x, g / 2, f"{g:.2f}", ha="center", va="center", fontsize=9.5, color=TEXT, alpha=0.85)
    ax.plot(xs, cum, color=AMBER, lw=2.6, marker="o", ms=7, label="Cumulative GPA", zorder=3)
    for x, h in zip(xs, history):
        if h.get("warning"):
            ax.plot(x, h["cgpa"], "o", ms=11, mfc="none", mec=RED, mew=2, zorder=4)
            ax.annotate(f"W{h['consecutive_warnings']}", (x, h["cgpa"]), xytext=(0, 12),
                        textcoords="offset points", ha="center", color=RED, fontsize=9, fontweight="bold")
    ax.annotate(f"{cum[-1]:.2f}", (xs[-1], cum[-1]), xytext=(10, -18 if history[-1].get("warning") else 6),
                textcoords="offset points", color=AMBER, fontsize=13, fontweight="bold")
    ax.axhline(threshold, color=RED, ls="--", lw=1.4, zorder=1, label=f"Warning line ({threshold:.2f})")
    ax.set_xticks(xs, [lb.replace(" ", "\n") for lb in labels] if len(labels) > 5 else labels)
    ax.set_ylim(0, 5.25)
    ax.set_ylabel("GPA (5.00 scale)")
    ax.legend(loc="upper right", frameon=False, labelcolor=TEXT, ncols=3, fontsize=9.5)
    trend = cum[-1] - cum[0] if len(cum) > 1 else 0
    _title(ax, f"Cumulative GPA {cum[-1]:.2f}  ({'+' if trend >= 0 else ''}{trend:.2f} since first term)",
           f"{name} · term GPA bars, cumulative line · red bars fall below the warning line")
    return _png(fig)


def grade_distribution(grades: list[str], name: str) -> bytes:
    _style()
    counts = [grades.count(g) for g in LETTERS]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    bars = ax.bar(LETTERS, counts, color=[RED if g == "F" else TEAL for g in LETTERS], alpha=0.8, zorder=2)
    for b, n in zip(bars, counts):
        if n:
            ax.text(b.get_x() + b.get_width() / 2, n + 0.1, str(n), ha="center", color=TEXT, fontsize=10)
    ax.set_ylabel("Courses")
    ax.yaxis.get_major_locator().set_params(integer=True)
    fails = grades.count("F")
    _title(ax, f"{len(grades)} graded courses, {fails} failed", f"{name} · letter grades on the 5-point scale")
    return _png(fig)


def degree_progress(audit: dict, name: str) -> bytes:
    _style()
    cats = audit["categories"]
    fig, ax = plt.subplots(figsize=(9, 3.9))
    ys = list(range(len(cats)))[::-1]
    for y, c in zip(ys, cats):
        e, p, r = c["earned"], c["in_progress"], c["remaining"]
        ax.barh(y, e, color=TEAL, height=0.55, zorder=2)
        ax.barh(y, p, left=e, color=VIOLET, height=0.55, zorder=2)
        ax.barh(y, r, left=e + p, color=SLATE, height=0.55, zorder=2)
        ax.text(c["required"] + 1, y, f"{e}/{c['required']}", va="center", color=TEXT, fontsize=10)
    ax.set_yticks(ys, [c["category"] for c in cats])
    ax.set_xlabel("Credit hours")
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0, max(c["required"] for c in cats) + 12)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=TEAL, label="Earned"), Patch(color=VIOLET, label="In progress"),
                       Patch(color=SLATE, label="Remaining")], loc="lower right", frameon=False,
              labelcolor=TEXT)
    _title(ax, f"{audit['earned_credits']} of {audit['required_credits']} credits earned "
               f"({audit['percent_complete']}%)", f"{name} · degree audit by requirement")
    return _png(fig)


def course_outcomes(info: dict) -> bytes:
    _style()
    dist = info["history"]["grade_distribution"]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    counts = [dist.get(g, 0) for g in LETTERS]
    ax.bar(LETTERS, counts, color=[RED if g == "F" else VIOLET for g in LETTERS], alpha=0.85, zorder=2)
    ax.set_ylabel("Students")
    h = info["history"]
    _title(ax, f"{info['code']} {info['title']}: {h['pass_rate_pct']}% pass rate",
           f"{h['graded_attempts']} anonymised attempts over {h['terms']} terms · average "
           f"{h['avg_grade_points']} / 5.00")
    return _png(fig)


def roadmap(estimate: dict, name: str) -> bytes:
    _style()
    plan = estimate["roadmap"]
    rows = max((len(t["courses"]) for t in plan), default=1)
    fig, ax = plt.subplots(figsize=(max(7.5, 2.3 * len(plan)), 1.2 + 0.62 * rows))
    ax.axis("off")
    for i, t in enumerate(plan):
        last = i == len(plan) - 1
        ax.text(i * 2.3 + 1.0, 0.75, t["label"], ha="center", fontsize=11.5, fontweight="bold",
                color=AMBER if last else TEXT)
        ax.text(i * 2.3 + 1.0, 0.35, f"{t['credits']} credits", ha="center", fontsize=9, color=MUTED)
        for j, code in enumerate(t["courses"]):
            box = FancyBboxPatch((i * 2.3 + 0.1, -0.55 - j * 0.62), 1.8, 0.46,
                                 boxstyle="round,pad=0.02,rounding_size=0.12",
                                 fc=PANEL, ec=AMBER if (last and code.startswith("CS 49")) else GRID, lw=1.2)
            ax.add_patch(box)
            ax.text(i * 2.3 + 1.0, -0.32 - j * 0.62, code, ha="center", va="center", fontsize=10, color=TEXT)
    ax.set_xlim(-0.1, len(plan) * 2.3)
    ax.set_ylim(-0.7 - rows * 0.62, 1.75)
    ax.text(0.1, 1.5, f"Graduation: {estimate['expected_graduation']}", fontsize=15, fontweight="bold",
            color=TEXT, va="center")
    ax.text(0.1, 1.15, f"{name} · {estimate['assumptions']}", fontsize=9.5, color=MUTED, va="center")
    return _png(fig)
