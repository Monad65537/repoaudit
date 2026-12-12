"""Tight resource limits (T-ACC-007). Real: synthetic trees in ``tmp_path`` audited with
small ``ScanLimits``; nothing is simulated."""

import json
from pathlib import Path

import pytest

from helpers.repo_builder import Tree, build, nested
from repoaudit.audit import run_audit
from repoaudit.constants import OutputFormat
from repoaudit.limits import ScanLimits
from repoaudit.paths import validate_root
from repoaudit.reporting import render_report
from repoaudit.reporting.serialize import build_report

pytestmark = pytest.mark.trace("T-ACC-007")

BASE: Tree = {"README.md": "# Demo\n"}
SMALL = {"max_file_bytes": 128, "max_total_read_bytes": 100_000, "binary_sniff_bytes": 16}

CASES = [
    pytest.param(
        {**BASE, **nested(6, {"deep.txt": "d"})},
        ScanLimits(max_depth=3, **SMALL),
        "depth_limit",
        id="depth",
    ),
    pytest.param(
        {**BASE, **{f"f{i:02}.txt": "x" for i in range(20)}},
        ScanLimits(max_entries=8, max_directory_entries=8, **SMALL),
        "entry_limit",
        id="entries",
    ),
    pytest.param(
        {**BASE, "wide": {f"f{i:02}.txt": "x" for i in range(12)}},
        ScanLimits(max_directory_entries=10, **SMALL),
        "directory_entry_limit",
        id="directory-entries",
    ),
    pytest.param(
        {**BASE, "big.txt": "y" * 300},
        ScanLimits(**SMALL),
        "file_too_large",
        id="file-size",
    ),
    pytest.param(
        {**BASE, "a.txt": "a" * 90, "b.txt": "b" * 90, "c.txt": "c" * 90},
        ScanLimits(max_file_bytes=128, max_total_read_bytes=200, binary_sniff_bytes=16),
        "read_budget_exhausted",
        id="read-budget",
    ),
]


@pytest.mark.parametrize(("tree", "limits", "reason"), CASES)
def test_each_limit_is_reported_and_deterministic(
    tmp_path: Path, tree: Tree, limits: ScanLimits, reason: str
) -> None:
    root = build(tmp_path / "repo", tree)
    outcomes = [run_audit(validate_root(str(root)), limits) for _ in range(2)]
    assert outcomes[0] == outcomes[1]
    outcome = outcomes[0]
    assert outcome.scan_complete is False
    assert reason in [item.value for item in outcome.incomplete_reasons]
    assert reason in [skip.reason.value for skip in outcome.skips]
    for output_format in OutputFormat:
        rendered = {render_report(build_report(item, None), output_format) for item in outcomes}
        assert len(rendered) == 1, output_format  # byte-identical across runs
    text = render_report(build_report(outcome, None), OutputFormat.TEXT)
    assert f"Scan: INCOMPLETE ({reason}" in text
    markdown = render_report(build_report(outcome, None), OutputFormat.MARKDOWN)
    assert "| Scan | INCOMPLETE \\(" + reason.replace("_", "\\_") in markdown
    report = json.loads(render_report(build_report(outcome, None), OutputFormat.JSON))
    assert report["summary"]["scan_complete"] is False
    assert reason in report["scan"]["incomplete_reasons"]
    assert report["summary"]["score"] <= report["summary"]["score_upper_bound"]
