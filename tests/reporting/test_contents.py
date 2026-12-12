"""Report completeness, finding metadata and public ordering."""

from dataclasses import replace
from pathlib import Path

import pytest

from helpers.audit_helpers import audit
from helpers.doc_tables import marked_table, read_document
from helpers.repo_builder import build
from helpers.schema_check import validate_report
from helpers.secrets_factory import aws_access_key_id
from repoaudit.constants import OutputFormat
from repoaudit.limits import ScanLimits
from repoaudit.reporting import render_report
from repoaudit.reporting.serialize import build_report


@pytest.mark.trace("T-RPT-007", "T-RPT-010")
@pytest.mark.parametrize("output_format", list(OutputFormat))
def test_report_sections_include_static_limitations_and_qualified_findings(
    tmp_path: Path,
    output_format: OutputFormat,
) -> None:
    key = aws_access_key_id()
    outcome = audit(build(tmp_path / "repo", {"conf.txt": key, "bad.txt": b"\xff"}))
    report = build_report(outcome, 100.0)
    text = render_report(report, output_format)
    assert "not verified vulnerabilities" in text
    assert (
        "Potential secret (AWS access key ID)." in text
        or "Potential secret (AWS access key ID)" in text.replace("\\", "")
    )
    assert "heuristic" in text
    assert "unsupported_encoding" in text.replace("\\", "")
    assert "L16" in text
    assert key not in text
    assert report["summary"]["threshold_met"] is False
    assert report["disclaimer"] in text
    assert {part.split(".", 1)[0] for part in report["limitations"]} == {
        "L1",
        "L2",
        "L3",
        "L4",
        "L5",
        "L6",
        "L7",
        "L8",
        "L16",
    }
    if output_format != OutputFormat.JSON:
        assert all(
            heading in text
            for heading in (
                "Categories",
                "Rules",
                "Findings",
                "Recommendations",
                "Scan details",
                "Limitations",
                "Disclaimer",
            )
        )
    validate_report(report)


@pytest.mark.trace("T-RPT-008")
def test_order_and_caps_are_independent_of_input_finding_order(tmp_path: Path) -> None:
    key = aws_access_key_id()
    root = build(
        tmp_path / "repo",
        {
            "Z.py": f"test\n{key}\n{key}\n",
            "a.py": f"{key}\n",
            "vendor": {},
            ".git": {},
            "deep": {"sub": {}},
            "other": {"sub": {}},
        },
    )
    limits = ScanLimits(max_depth=1, max_listed_skips=1, max_findings_per_rule=2)
    outcome = audit(root, limits=limits)
    reversed_findings = tuple(replace(row, findings=row.findings[::-1]) for row in outcome.results)
    reversed_input = replace(
        outcome,
        results=reversed_findings,
        skips=outcome.skips[::-1],
        excluded=outcome.excluded[::-1],
    )
    report = build_report(reversed_input, None)
    assert report == build_report(outcome, None)
    observed = [item for item in report["findings"] if item["rule_id"] == "SEC-002"]
    assert [(item["code"], item["path"], item["line"]) for item in observed] == [
        ("SEC-002.truncated", None, None),
        ("SEC-002.aws-access-key-id", "Z.py", 2),
        ("SEC-002.aws-access-key-id", "Z.py", 3),
    ]
    assert [item["id"] for item in report["findings"]] == [
        f"F{index:04d}" for index in range(1, len(report["findings"]) + 1)
    ]
    assert [item["path"] for item in report["scan"]["excluded"]] == [".git", "vendor"]
    assert report["scan"]["skipped_total"] == 4
    assert [item["path"] for item in report["scan"]["skipped"]] == [".git"]
    trace_rows = marked_table(read_document("docs/REQUIREMENTS_TRACEABILITY.md"), "rule-trace")
    order = {row[0]: index for index, row in enumerate(trace_rows)}
    assert [rule["id"] for rule in report["rules"]] == list(order)
    recommendations = report["recommendations"]
    assert recommendations == sorted(
        recommendations, key=lambda item: (-item["points_available"], order[item["rule_id"]])
    )
