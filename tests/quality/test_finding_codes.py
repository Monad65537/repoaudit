"""Appendix C matches the active registry, and each code has a reachable production path."""

from pathlib import Path

import pytest

from helpers.audit_helpers import audit, synthetic_audit
from helpers.doc_tables import marked_table, read_document
from helpers.repo_builder import Tree, build
from helpers.secrets_factory import pattern_example
from repoaudit.analysis import Analysis
from repoaudit.context import build_context
from repoaudit.engine import evaluate_all
from repoaudit.limits import ScanLimits
from repoaudit.models import (
    SECRET_PATTERN_IDS,
    Classification,
    Content,
    Encoding,
    Entry,
    EntryKind,
    FileAnalysis,
    Finding,
    Inventory,
    ReadStatistics,
    ScanStatistics,
    Severity,
)
from repoaudit.paths import RelPath, validate_root
from repoaudit.rules.catalog import RULES
from repoaudit.rules.finding_codes import FINDING_CODES

pytestmark = pytest.mark.trace("T-CAT-009")


def _documented_codes() -> dict[str, tuple[str, ...]]:
    rows = marked_table(read_document("SPECIFICATION.md"), "finding-code-table")
    assert [rule_id for rule_id, _, _ in rows] == [spec.id for spec in RULES]
    assert all(description for _, _, description in rows)
    return {
        rule_id: tuple(f"{rule_id}.{suffix.strip(' `')}" for suffix in suffixes.split(", "))
        for rule_id, suffixes, _ in rows
    }


def test_frozen_finding_code_catalog_matches_runtime_registrations() -> None:
    documented = _documented_codes()
    assert documented == FINDING_CODES
    codes = [code for values in documented.values() for code in values]
    assert len(codes) == len(set(codes))


def _case_variant_findings(root: Path) -> tuple[Finding, ...]:
    """Simulate case-distinct root filenames for hosts that cannot create them."""
    paths = tuple(
        RelPath((name,))
        for name in (".GITATTRIBUTES", ".GITIGNORE", ".gitattributes", ".gitignore")
    )
    limits = ScanLimits(max_findings_per_rule=1)
    findings = []
    for content in (b"# comment\n", b"__pycache__/\n"):
        inventory = Inventory(
            validate_root(str(root)),
            None,
            tuple(
                Entry(
                    path, EntryKind.FILE, path.name, size=len(content), identity=(0, i), mtime_ns=0
                )
                for i, path in enumerate(paths)
            ),
            (),
            (),
            (),
            ScanStatistics(files_seen=4),
        )
        analyses = tuple(
            FileAnalysis(
                path,
                Classification.TEXT,
                len(content),
                Encoding.UTF_8,
                1,
                content=Content(content, Encoding.UTF_8),
            )
            for path in paths
        )
        analysis = Analysis(
            analyses, paths, ReadStatistics(files_read=4, bytes_read=4 * len(content))
        )
        for row in evaluate_all(build_context(inventory, analysis, limits)):
            findings.extend(row.findings)
    return tuple(findings)


def test_every_documented_code_is_emitted_and_uses_safe_metadata(tmp_path: Path) -> None:
    secret_text = "\n".join(pattern_example(pattern_id) for pattern_id in SECRET_PATTERN_IDS)
    tree: Tree = {
        "README.md": "short",
        "LICENSE": "small",
        "LICENSE-alternate": "short",
        ".gitignore": "__pycache__/\n",
        ".gitattributes": "# empty\n",
        ".gitlab-ci.yml": "uses: x/y@v1\nrun: curl https://example.invalid/x | sh\n" * 3,
        "src": {"one.py": "a\n" * 1001, "two.go": "b\n" * 1001},
        ".env": "",
        "sample.key": "",
        "redaction.txt": secret_text,
        **{f"file{i:02}.txt": "abc" for i in range(31)},
    }
    empty = build(tmp_path / "empty", {})
    populated = build(tmp_path / "populated", tree)
    limits = ScanLimits(max_findings_per_rule=1, large_file_bytes=2)
    names = ["AUX", "README", "Readme", "a:b", "trailing."]
    outcomes = (
        audit(empty),
        audit(populated, limits=ScanLimits(large_file_bytes=2)),
        audit(populated, limits=limits),
        synthetic_audit(empty, links=names),
        synthetic_audit(empty, links=names, limits=limits),
    )
    findings = tuple(f for outcome in outcomes for row in outcome.results for f in row.findings)
    findings += _case_variant_findings(empty)
    assert {finding.code for finding in findings} == {
        code for codes in _documented_codes().values() for code in codes
    }
    specs = {spec.id: spec for spec in RULES}
    for finding in findings:
        assert finding.confidence is specs[finding.rule_id].confidence
        assert finding.message.isascii()
        if finding.code.endswith((".truncated", ".no-subject")):
            assert finding.severity is Severity.INFO
            assert finding.path is None
            assert finding.line is None
        else:
            assert finding.severity is specs[finding.rule_id].severity
        if finding.code.removeprefix("SEC-002.") in SECRET_PATTERN_IDS:
            assert finding.path is not None
            assert finding.line is not None
            assert finding.message.startswith("Potential secret (")
