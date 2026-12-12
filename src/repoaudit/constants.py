"""Shared constants and small shared type definitions."""

from enum import StrEnum
from typing import Final

TOOL_NAME: Final = "repoaudit"
"""Distribution, command and import name."""

MAX_SCORE: Final = 100
"""Maximum total score. The category maxima always sum to this value."""

REPORT_SCHEMA_VERSION: Final = "1.0"
"""Version of the JSON report schema (SPECIFICATION.md Section 9.2)."""


class OutputFormat(StrEnum):
    """Report formats accepted by ``repoaudit scan --format``."""

    TEXT = "text"
    JSON = "json"
    MARKDOWN = "markdown"


DEFAULT_OUTPUT_FORMAT: Final = OutputFormat.TEXT
