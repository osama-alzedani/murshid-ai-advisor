"""Central configuration.

Policy defaults follow published Saudi undergraduate regulations:

* 5-point grade scale, academic warning below a cumulative GPA of 2.00 / 5.00 and
  dismissal after three consecutive warnings -- King Khalid University (KKU),
  College of Business "Students policies" page.
* Course-load limits, the repeat rule (all attempts count in the GPA), rating bands
  and honours -- King Fahd University of Petroleum & Minerals (KFUPM) Academic
  Regulations, used here as a published example of the unified regulations.

These are *defaults for a prototype*. Check them against your own university's
current regulations before relying on any answer.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DB_PATH = Path(os.getenv("MURSHID_DB", str(DATA_DIR / "registrar.db")))
POLICY_PATH = Path(__file__).resolve().parent / "data" / "policies.md"

# LLM settings (used only by the LangChain engine).
# Any "provider:model" string accepted by langchain.chat_models.init_chat_model works,
# e.g. "openai:gpt-5.5", "google_genai:gemini-3.6-flash", "ollama:qwen3:8b".
MODEL_ID = os.getenv("MURSHID_MODEL", "")

# The academic calendar used by the synthetic registrar database.
CURRENT_TERM = "1448-1"   # in progress (Fall 2026)
PLANNING_TERM = "1448-2"  # open for registration (Spring 2027)
DEFAULT_STUDENT = os.getenv("MURSHID_STUDENT", "S-1001")


@dataclass(frozen=True)
class Policy:
    """Academic rules the advisor applies. Every value is configurable."""

    grade_points: dict = field(default_factory=lambda: {
        "A+": 5.00, "A": 4.75, "B+": 4.50, "B": 4.00, "C+": 3.50,
        "C": 3.00, "D+": 2.50, "D": 2.00, "F": 1.00,
    })
    # Lowest percentage for each letter grade.
    grade_floors: dict = field(default_factory=lambda: {
        "A+": 95, "A": 90, "B+": 85, "B": 80, "C+": 75,
        "C": 70, "D+": 65, "D": 60, "F": 0,
    })
    passing_floor: int = 60
    warning_threshold: float = 2.00      # cumulative GPA below this -> academic warning
    max_consecutive_warnings: int = 3    # the third consecutive warning -> dismissal
    repeat_policy: str = "all_attempts"  # or "latest_attempt"
    min_load: int = 12
    max_load: int = 19
    max_load_on_warning: int = 15
    max_load_high_gpa: int = 21
    high_gpa_threshold: float = 4.00
    senior_standing_credits: int = 95    # needed for the graduation project
    graduation_min_cgpa: float = 2.00
    rating_bands: tuple = (
        (4.50, "Excellent"), (3.75, "Very Good"), (2.75, "Good"), (2.00, "Pass"),
    )
    first_honours: float = 4.75
    second_honours: float = 4.25
    at_risk_margin: float = 0.25         # within this distance of the warning line -> "at risk"


POLICY = Policy()
