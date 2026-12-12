"""Documentation facts: non-whitespace counts and heading extraction (Section 7.5).

Heading syntax is recognized with string operations rather than the regular expressions
quoted in Section 7.5, because the ATX expression ``^ {0,3}#{1,6}[ \\t]+(.+?)[ \\t#]*$``
backtracks quadratically on long lines of spaces. The functions below recognize the same
headings; they differ only for heading texts consisting solely of blanks, which no
keyword pattern can match.
"""

import re
from collections.abc import Iterator
from typing import Final

from repoaudit.facts.ci import text_lines

_SETEXT_CHARACTERS: Final = frozenset("=-~^*+#\"'`")
_HTML_OPEN: Final = re.compile(r"<h[1-6]", re.IGNORECASE)
_HTML_CLOSE: Final = re.compile(r"</h[1-6]>", re.IGNORECASE)

INSTALLATION_HEADING: Final = re.compile(
    r"\b(?:install|installation|installing|setup|set up|getting started)\b", re.IGNORECASE
)
USAGE_HEADING: Final = re.compile(
    r"\b(?:usage|example|examples|quick ?start|tutorial|how to use)\b", re.IGNORECASE
)


def non_whitespace_count(text: str) -> int:
    return sum(1 for character in text if not character.isspace())


def _fence(line: str) -> tuple[str, int] | None:
    """Return the fence character and length if ``line`` opens or closes a fence."""
    stripped = line.lstrip(" ")
    if len(line) - len(stripped) > 3 or not stripped:
        return None
    character = stripped[0]
    if character not in "`~":
        return None
    length = len(stripped) - len(stripped.lstrip(character))
    return (character, length) if length >= 3 else None


def _atx(line: str) -> str | None:
    stripped = line.lstrip(" ")
    if len(line) - len(stripped) > 3:
        return None
    level = len(stripped) - len(stripped.lstrip("#"))
    rest = stripped[level:]
    if not 1 <= level <= 6 or not rest or rest[0] not in " \t":
        return None
    rest = rest.lstrip(" \t")
    if not rest:
        return None
    text = rest.rstrip(" \t#")
    return text if text else rest[:1]


def _prefixed(line: str, marker: str, *, maximum: int | None) -> str | None:
    """AsciiDoc (``=``, at most 6) and Org (``*``) headings: markers, blank, text."""
    level = len(line) - len(line.lstrip(marker))
    if level < 1 or (maximum is not None and level > maximum):
        return None
    rest = line[level:]
    if not rest or rest[0] not in " \t":
        return None
    text = rest.lstrip(" \t")
    return text or None


def _is_underline(line: str) -> bool:
    stripped = line.rstrip()
    return len(stripped) >= 3 and stripped[0] in _SETEXT_CHARACTERS and len(set(stripped)) == 1


def headings(text: str) -> Iterator[str]:
    """Yield heading texts of a decoded README in document order."""
    fence: tuple[str, int] | None = None
    previous: str | None = None
    for line in text_lines(text):
        marker = _fence(line)
        if fence is not None:
            closes = marker is not None and marker[0] == fence[0] and marker[1] >= fence[1]
            if closes and not line.strip().strip(fence[0]):
                fence = None
            previous = None
            continue
        if marker is not None:
            fence = marker
            previous = None
            continue
        found = False
        for candidate in (
            _atx(line),
            _prefixed(line, "=", maximum=6),
            _prefixed(line, "*", maximum=None),
        ):
            if candidate is not None:
                yield candidate
                found = True
                break
        if not found:
            yield from _html_headings(line)
        if previous is not None and previous.strip() and _is_underline(line):
            yield previous.strip()
        previous = line


def _html_headings(line: str) -> Iterator[str]:
    """Find the delimiters in one forward pass without imposing a length cap."""
    position = 0
    while opening := _HTML_OPEN.search(line, position):
        end = line.find(">", opening.end())
        if end == -1:
            break
        closing = _HTML_CLOSE.search(line, end + 1)
        if closing is None:
            break
        yield line[end + 1 : closing.start()]
        position = closing.end()


def has_heading(text: str, pattern: re.Pattern[str]) -> bool:
    return any(pattern.search(heading) is not None for heading in headings(text))
