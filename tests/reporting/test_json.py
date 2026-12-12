"""Ordered public JSON, schema constraints, and status and basis coverage."""

import json
from pathlib import Path

import pytest

from helpers.audit_helpers import audit
from helpers.repo_builder import build
from helpers.schema_check import SCHEMA, SchemaError, validate_report
from repoaudit.reporting import json_report
from repoaudit.reporting.serialize import build_report


@pytest.mark.trace("T-RPT-001")
def test_public_keys_match_the_specified_structure_and_order(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", {"bad.txt": b"\xff", "README.md": "# Demo", ".env": ""})
    report = json.loads(json_report.render(build_report(audit(root), 22.5)))
    assert SCHEMA["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    validate_report(report)
    assert tuple(report) == (
        "schema_version",
        "tool",
        "target",
        "summary",
        "scan",
        "categories",
        "rules",
        "findings",
        "recommendations",
        "limitations",
        "disclaimer",
    )
    assert tuple(report["tool"]) == ("name", "version")
    assert tuple(report["target"]) == ("name", "vcs")
    assert tuple(report["summary"]) == (
        "score",
        "max_score",
        "inconclusive_points",
        "score_upper_bound",
        "threshold",
        "threshold_met",
        "scan_complete",
        "rules_total",
        "rules_passed",
        "rules_failed",
        "rules_inconclusive",
    )
    assert tuple(report["scan"]) == (
        "complete",
        "incomplete_reasons",
        "statistics",
        "limits",
        "excluded",
        "skipped",
        "skipped_total",
        "diagnostics",
    )
    assert tuple(report["scan"]["statistics"]) == (
        "directories_listed",
        "files_seen",
        "files_read",
        "bytes_read",
        "binary_files",
        "links_skipped",
        "special_files_skipped",
        "directories_excluded",
    )
    assert tuple(report["scan"]["limits"]) == (
        "max_depth",
        "max_entries",
        "max_directory_entries",
        "max_file_bytes",
        "max_total_read_bytes",
        "binary_sniff_bytes",
        "max_secret_hits_per_file",
        "max_findings_per_rule",
        "max_evidence_items",
        "max_listed_skips",
        "large_file_bytes",
        "max_source_lines",
    )
    assert tuple(report["scan"]["diagnostics"][0]) == ("code", "path", "detail")
    assert tuple(report["categories"][0]) == (
        "id",
        "title",
        "score",
        "max_points",
        "inconclusive_points",
        "rules_passed",
        "rules_failed",
        "rules_inconclusive",
    )
    assert tuple(report["rules"][0]) == (
        "id",
        "category",
        "title",
        "weight",
        "status",
        "basis",
        "points",
        "archetype",
        "confidence",
        "prerequisite",
        "summary",
        "evidence",
        "inconclusive_reasons",
        "recommendation",
    )
    assert tuple(report["findings"][0]) == (
        "id",
        "rule_id",
        "code",
        "severity",
        "confidence",
        "path",
        "line",
        "message",
    )
    assert tuple(report["recommendations"][0]) == ("rule_id", "status", "points_available", "text")
    assert report["summary"]["threshold"] == 22.5
    assert report["scan"]["diagnostics"] == [
        {"code": "unsupported_encoding", "path": "bad.txt", "detail": None}
    ]


@pytest.mark.trace("T-RPT-001")
@pytest.mark.parametrize(
    ("section", "key", "invalid"),
    [
        ("summary", "score", -1),
        ("summary", "score", True),
        ("summary", "max_score", 101),
        ("summary", "threshold", float("inf")),
        ("summary", "threshold", 101),
        ("summary", "threshold", 30),
        ("summary", "rules_total", 33),
        ("scan", "complete", "yes"),
        ("scan", "incomplete_reasons", ["permission_denied"]),
        ("rules", "status", "unknown"),
        ("rules", "basis", "within_threshold"),
        ("rules", "points", 1),
        ("rules", "recommendation", None),
        ("findings", "line", 0),
        ("findings", "line", 12),
        ("findings", "confidence", "certain"),
        ("target", "vcs", "svn"),
    ],
)
def test_schema_rejects_malformed_reports(
    tmp_path: Path,
    section: str,
    key: str,
    invalid: object,
) -> None:
    report = json.loads(json_report.render(build_report(audit(tmp_path), None)))
    value = report[section]
    if isinstance(value, list):
        value = value[0]
    value[key] = invalid
    with pytest.raises(SchemaError, match="report"):
        validate_report(report)


@pytest.mark.trace("T-RPT-001")
def test_schema_refuses_private_or_missing_fields_and_non_finite_output(tmp_path: Path) -> None:
    rendered = build_report(audit(tmp_path), None)
    original = json_report.render(rendered)
    report = json.loads(original)
    report["scan"]["inventory"] = {"raw": "this field is outside the public contract"}
    with pytest.raises(SchemaError, match="unexpected properties"):
        validate_report(report)
    report = json.loads(original)
    del report["rules"][0]["basis"]
    with pytest.raises(SchemaError, match="required properties missing"):
        validate_report(report)
    rendered["summary"]["threshold"] = float("nan")
    with pytest.raises(ValueError, match="JSON compliant"):
        json_report.render(rendered)


@pytest.mark.trace("T-RPT-001")
def test_json_serializes_inconclusive_prerequisites(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Simulate a CI directory listing refusal under the real root."""
    root = build(tmp_path / "repo", {".github": {"workflows": {"build.yml": ""}}})
    outcome = audit(root, monkeypatch, unlisted=[".github/workflows"])
    report = json.loads(json_report.render(build_report(outcome, None)))
    validate_report(report)
    assert {
        item["id"] for item in report["rules"] if item["basis"] == "prerequisite_inconclusive"
    } == {
        "CI-002",
        "CI-003",
        "CI-004",
        "CI-005",
        "TST-004",
    }
