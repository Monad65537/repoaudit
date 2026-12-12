"""Parsing helpers for the Markdown tables of the project documents."""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def read_document(relative_path: str) -> str:
    """Read a project document as UTF-8 text."""
    return (REPO_ROOT / relative_path).read_text(encoding="utf-8")


def split_row(line: str) -> list[str]:
    """Split a Markdown table row into stripped cells, honoring escaped pipes."""
    cells = re.split(r"(?<!\\)\|", line.strip())[1:-1]
    return [cell.strip().replace("\\|", "|") for cell in cells]


def parse_table(lines: list[str]) -> list[list[str]]:
    """Parse table lines (header, separator, rows) into rows of cells, without the header."""
    rows = [line for line in lines if line.lstrip().startswith("|")]
    return [split_row(line) for line in rows[2:]]


def marked_table(text: str, marker: str) -> list[list[str]]:
    """Return the rows of the table between ``<!-- marker:begin -->`` and ``:end`` markers."""
    match = re.search(rf"<!-- {marker}:begin -->(.*?)<!-- {marker}:end -->", text, re.DOTALL)
    if match is None:
        raise AssertionError(f"marker {marker!r} not found")
    return parse_table(match.group(1).strip().splitlines())


def section(text: str, heading: str) -> str:
    """Return the body of the Markdown section whose heading line starts with ``heading``."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(heading))
    level = len(heading) - len(heading.lstrip("#"))
    body: list[str] = []
    for line in lines[start + 1 :]:
        stripped = line.lstrip("#")
        line_level = len(line) - len(stripped)
        if line_level and line_level <= level and stripped.startswith(" "):
            break
        body.append(line)
    return "\n".join(body)


def first_table(text: str, heading: str) -> list[list[str]]:
    """Return the rows of the first table in the section starting with ``heading``."""
    lines = section(text, heading).splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("|"))
    end = start
    while end < len(lines) and lines[end].startswith("|"):
        end += 1
    return parse_table(lines[start:end])


def unquote(cell: str) -> str:
    """Remove surrounding backticks from a table cell."""
    return cell.strip("`")
