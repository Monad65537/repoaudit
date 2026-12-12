"""JSON report renderer (SPECIFICATION.md Section 9.2)."""

import json

from repoaudit.reporting.serialize import Report


def render(report: Report) -> str:
    """Return the documented JSON representation with one trailing LF."""
    return json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
