"""Terminal and Markdown safety for untrusted display paths."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from helpers.audit_helpers import synthetic_audit
from repoaudit.constants import OutputFormat
from repoaudit.paths import escape_text
from repoaudit.reporting import render_report
from repoaudit.reporting.sanitize import markdown_text
from repoaudit.reporting.serialize import build_report


@pytest.mark.trace("T-RPT-006")
def test_filename_cannot_inject_control_codes_or_report_structure(tmp_path: Path) -> None:
    """Use a simulated filename with characters some Windows filesystems reject."""
    name = "x\x1b[31m\n## _next_ `x` ![link](url) | <img> & \u202e\udc80\ud800"
    outcome = synthetic_audit(tmp_path / "repo", links=[name])
    outcome = replace(outcome, target_name=escape_text(name))
    report = build_report(outcome, None)
    result = [
        finding for finding in report["findings"] if finding["code"] == "STR-005.reserved-character"
    ]
    assert len(result) == 1
    display = r"x\u001B[31m\u000A## _next_ `x` ![link](url) | <img> & \u202E\x80\uD800"
    assert result[0]["path"] == display
    for output_format in OutputFormat:
        rendered = render_report(report, output_format)
        for code_point in ("\x1b", "\u202e", "\udc80", "\ud800"):
            assert code_point not in rendered
        assert "\n## _next_" not in rendered
        rendered.encode("utf-8")
    text = render_report(report, OutputFormat.TEXT)
    assert display in text
    data = json.loads(render_report(report, OutputFormat.JSON))
    assert data["target"]["name"] == display

    markdown = render_report(report, OutputFormat.MARKDOWN)
    assert "![link](url)" not in markdown
    assert "<img>" not in markdown
    # Both the target cell and finding cell show the same escaped display path.
    expected = (
        r"x\\u001B\[31m\\u000A\#\# \_next\_ \`x\` \!\[link\]\(url\) &#124; "
        r"&lt;img&gt; &amp; \\u202E\\x80\\uD800"
    )
    assert markdown.count(expected) == 2
    finding_line = next(
        line for line in markdown.splitlines() if expected in line and "reserved" in line
    )
    assert finding_line.count("|") == 9


@pytest.mark.trace("T-RPT-006")
def test_sanitizer_breaks_bare_links_mentions_and_preexisting_entities() -> None:
    payload = "https://example.invalid/@alias [ref](url) &lt;a&gt; <tag> `|`"
    assert markdown_text(payload) == (
        r"https&#58;//example\.invalid/&#64;alias \[ref\]\(url\) "
        r"&amp;lt;a&amp;gt; &lt;tag&gt; \`&#124;\`"
    )


@pytest.mark.trace("T-RPT-006")
def test_sanitizer_neutralizes_math_delimiters() -> None:
    """Regression for D-5A-02: ``$...$`` and ``$$...$$`` would render as GitHub math."""
    payload = "$\\Huge\\text{PASS}$ and $$x$$"
    escaped = markdown_text(payload)
    assert escaped == "\\$\\\\Huge\\\\text\\{PASS\\}\\$ and \\$\\$x\\$\\$"
    assert "$" not in escaped.replace("\\$", "")
