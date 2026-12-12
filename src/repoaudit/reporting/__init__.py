"""Render the public report in the requested format."""

from collections.abc import Callable

from repoaudit.constants import OutputFormat
from repoaudit.reporting import json_report, markdown_report, text_report
from repoaudit.reporting.serialize import Report

_RENDERERS: dict[OutputFormat, Callable[[Report], str]] = {
    OutputFormat.TEXT: text_report.render,
    OutputFormat.JSON: json_report.render,
    OutputFormat.MARKDOWN: markdown_report.render,
}


def render_report(report: Report, output_format: OutputFormat) -> str:
    """Render one representation of a public report."""
    return _RENDERERS[output_format](report)
