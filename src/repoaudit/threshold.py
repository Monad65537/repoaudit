"""Parsing and evaluation of ``--fail-under`` thresholds (SPECIFICATION.md Section 6.5)."""

import math
import re
from typing import Final

from repoaudit.constants import MAX_SCORE
from repoaudit.errors import ErrorCode, InputError

_THRESHOLD_SYNTAX: Final = re.compile(r"[0-9]{1,3}(?:\.[0-9]{1,6})?")


def parse_threshold(text: str) -> float:
    """Parse a threshold: 1-3 digits with an optional 1-6 digit fraction, within [0, 100]."""
    if not isinstance(text, str):
        raise TypeError("threshold must be a str")
    if _THRESHOLD_SYNTAX.fullmatch(text) is None:
        raise InputError(
            ErrorCode.INVALID_THRESHOLD,
            "expected a decimal score from 0 to 100 such as 75 or 72.5",
        )
    value = float(text)
    if value > MAX_SCORE:
        raise InputError(
            ErrorCode.INVALID_THRESHOLD,
            "the score threshold must be between 0 and 100",
        )
    return value


def display_threshold(value: float) -> str:
    """Show a parsed threshold without rounding across a boundary or using an exponent."""
    return f"{value:.6f}".rstrip("0").rstrip(".")


def threshold_met(score: int, threshold: float) -> bool:
    """Return whether ``score`` satisfies ``threshold`` (``score >= threshold``)."""
    if type(score) is not int:
        raise TypeError("score must be an int")
    if not 0 <= score <= MAX_SCORE:
        raise ValueError("score must be between 0 and 100")
    if type(threshold) not in (int, float):
        raise TypeError("threshold must be a number")
    if not math.isfinite(threshold) or not 0 <= threshold <= MAX_SCORE:
        raise ValueError("threshold must be a finite number between 0 and 100")
    return score >= threshold
