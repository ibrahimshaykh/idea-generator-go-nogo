"""M7 thresholds (harness/11). Unit-tested on synthetic series; change them only with the tests."""

from __future__ import annotations

WINDOW_MONTHS = 24
TREND_MONTHS = 12
RISING_SLOPE = 0.05  # normalised OLS slope of monthly mentions per month
RISING_P = 0.10  # Mann-Kendall significance
SATURATED_SIZE_PERCENTILE = 0.75
SATURATED_MIN_FUNDED = 3
MIN_GAP_SUPPORT = 3  # a gap needs at least this many supporting cards
MAX_GAP_EVIDENCE = 6
MIN_NICHE_SIZE = 15
LAUNCH_STAGES = frozenset({"launched", "open_source", "seed", "series_a", "series_b", "growth"})
COMPLAINT_PATTERNS = (
    "wish",
    "missing",
    "too slow",
    "no way to",
    "annoying",
    "frustrat",
    "tired of",
    "hate",
    "lack",
    "hard to",
    "difficult",
    "expensive",
    "tedious",
    "manual",
    "pain",
    "struggl",
    "waste",
    "can't",
    "cannot",
    "doesn't",
)
