"""Cross-platform behavior of complete audits (T-XPL-002, T-XPL-003). Both tests are real:
they audit synthetic trees created on the local file system."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from helpers import fs_caps
from helpers.audit_helpers import audit
from helpers.fixture_repositories import complete_tree, mixed_tree
from helpers.repo_builder import Tree, build
from repoaudit.audit import AuditOutcome
from repoaudit.cli import main

# Names that NTFS rejects or does not preserve but POSIX file systems accept.
POSIX_ONLY_NAMES = {
    "a:b.txt": "STR-005.reserved-character",
    "what?.md": "STR-005.reserved-character",
    "pipe|name": "STR-005.reserved-character",
    "star*.txt": "STR-005.reserved-character",
    'quote".txt': "STR-005.reserved-character",
    "angle<x>.txt": "STR-005.reserved-character",
    "tab\there": "STR-005.reserved-character",
    "trailing.": "STR-005.trailing-character",
    "trailing ": "STR-005.trailing-character",
}


@pytest.mark.trace("T-XPL-002")
def test_posix_only_names_are_flagged_where_they_can_exist(
    tmp_path: Path, capsysbinary: pytest.CaptureFixture[bytes]
) -> None:
    """Real: every POSIX-only name that the local file system accepts and preserves is
    reported by STR-005 with its code and escaped display path (probe per name)."""
    reasons = {name: fs_caps.name_skip_reason(tmp_path, name) for name in POSIX_ONLY_NAMES}
    creatable = sorted(name for name, reason in reasons.items() if reason is None)
    if not creatable:
        fs_caps.require("; ".join(sorted({str(reason) for reason in reasons.values()})))
    root = build(tmp_path / "repo", {"ok.txt": "x", **dict.fromkeys(creatable, "y")})
    assert main(["scan", str(root), "--format", "json"]) == 0
    report = json.loads(capsysbinary.readouterr().out)
    rule = next(item for item in report["rules"] if item["id"] == "STR-005")
    assert rule["status"] == "fail"
    flagged = [finding for finding in report["findings"] if finding["rule_id"] == "STR-005"]
    assert sorted(finding["code"] for finding in flagged) == sorted(
        POSIX_ONLY_NAMES[name] for name in creatable
    )
    assert all(finding["path"].isprintable() for finding in flagged)  # escaped for display


def _crlf(tree: Tree) -> Tree:
    """The same tree with every LF in file contents replaced by CRLF."""
    return {
        name: _crlf(value) if not isinstance(value, str) else value.replace("\n", "\r\n")
        for name, value in tree.items()
    }


@pytest.mark.trace("T-XPL-003")
@pytest.mark.parametrize("tree", [complete_tree, mixed_tree], ids=["complete", "mixed"])
def test_crlf_and_lf_variants_yield_identical_rule_results(
    tmp_path: Path, tree: Callable[[], Tree]
) -> None:
    """Real: CRLF line endings do not change any rule status, basis, score or finding."""
    lf = audit(build(tmp_path / "lf" / "repo", tree()))
    crlf = audit(build(tmp_path / "crlf" / "repo", _crlf(tree())))
    assert lf.scan_complete is crlf.scan_complete is True

    def summary(outcome: AuditOutcome) -> list[tuple[object, ...]]:
        return [
            (
                item.spec.id,
                item.status,
                item.basis,
                item.points,
                [(f.code, f.path, f.line) for f in item.findings],
            )
            for item in outcome.results
        ]

    assert summary(lf) == summary(crlf)
    assert lf.scores == crlf.scores
