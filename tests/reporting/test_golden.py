"""Independent semantic assertions and byte-for-byte golden reports for all five fixtures."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from helpers.audit_helpers import prepare_audit
from helpers.doc_tables import REPO_ROOT, marked_table, read_document
from helpers.fixture_repositories import complete_tree, mixed_tree
from helpers.repo_builder import Tree, build
from helpers.schema_check import validate_report
from helpers.secrets_factory import aws_access_key_id
from repoaudit.cli import main

GOLDEN = REPO_ROOT / "tests/reporting/golden"
_RULE_TRACE = marked_table(read_document("docs/REQUIREMENTS_TRACEABILITY.md"), "rule-trace")
_RULE_SPECS = marked_table(read_document("SPECIFICATION.md"), "rule-table")
_STATUSES = {"P": "pass", "F": "fail", "I": "inconclusive"}
_TEXT_STATUSES = {"PASS": "pass", "FAIL": "fail", "????": "inconclusive"}
_CATEGORY_IDS = ("documentation", "structure", "testing", "ci_cd", "security", "maintainability")
_CATEGORY_TITLES = (
    "Documentation",
    "Repository structure",
    "Testing",
    "CI/CD",
    "Security hygiene",
    "Maintainability",
)
_MAXIMA = (20, 15, 20, 15, 20, 10)
_EMPTY_SUBJECTS = {"STR-004", "STR-005", "STR-006", "SEC-002", "SEC-003", "MNT-005"}
_MIXED_VIOLATIONS = {
    "CI-003": "unpinned-action",
    "CI-004": "pipe-to-shell",
    "SEC-002": "aws-access-key-id",
    "SEC-003": "sensitive-file",
    "MNT-005": "long-file",
}
_PASS_BASES = {
    "presence": "evidence_found",
    "absence": "no_violation",
    "measurement": "within_threshold",
}

type Bounds = tuple[int, int]
type RuleRow = tuple[str, str, int, int, str]
type CheckReport = Callable[[str, Bounds, tuple[Bounds, ...], list[RuleRow], list[str], bool], None]

# Category lower/upper bounds transcribed from Plan Section 9 and verified independently.
FIXTURES = [
    ("empty", 0, {}, (0, 0), ((0, 0),) * 6),
    (
        "minimal",
        1,
        {"README.md": "# Demo\n"},
        (22, 22),
        ((4, 4), (6, 6), (0, 0), (0, 0), (12, 12), (0, 0)),
    ),
    (
        "complete",
        2,
        complete_tree(),
        (100, 100),
        ((20, 20), (15, 15), (20, 20), (15, 15), (20, 20), (10, 10)),
    ),
    ("mixed", 3, mixed_tree(), (45, 45), ((11, 11), (13, 13), (10, 10), (8, 8), (0, 0), (3, 3))),
    (
        "incomplete",
        4,
        complete_tree(incomplete=True),
        (90, 100),
        ((20, 20), (15, 15), (20, 20), (15, 15), (12, 20), (8, 10)),
    ),
]


def _block(text: str, heading: str) -> list[str]:
    return text.split(f"\n{heading}\n", 1)[1].lstrip("\n").split("\n\n", 1)[0].splitlines()


def _markdown_rows(text: str, heading: str) -> list[list[str]]:
    return [
        [
            cell.strip().replace("\\-", "-").replace("\\_", "_").replace("\\.", ".")
            for cell in line[1:-1].split("|")
        ]
        for line in _block(text, heading)[2:]
        if line.startswith("|")
    ]


def _numbers(fraction: str) -> tuple[int, int]:
    lower, maximum = fraction.split("/")
    return int(lower), int(maximum)


def _expected_rules(fixture: str, column: int) -> tuple[list[RuleRow], list[str]]:
    statuses = {row[0]: _STATUSES[row[3 + column]] for row in _RULE_TRACE}
    rules, findings = [], []
    for rule_id, _, _, weight, archetype, _, _, prerequisite in _RULE_SPECS:
        status, available = statuses[rule_id], int(weight)
        if status == "pass":
            rules.append((rule_id, status, available, available, _PASS_BASES[archetype]))
            continue
        if status == "inconclusive":
            rules.append((rule_id, status, 0, available, "evidence_not_inspectable"))
            continue
        if prerequisite != "-" and statuses[prerequisite] == "fail":
            basis, suffix = "prerequisite_failed", "prerequisite"
        elif fixture == "mixed" and rule_id in _MIXED_VIOLATIONS:
            basis, suffix = "violation_found", _MIXED_VIOLATIONS[rule_id]
        elif (fixture == "empty" and rule_id in _EMPTY_SUBJECTS) or (
            fixture == "minimal" and rule_id == "MNT-005"
        ):
            basis, suffix = "no_subject", "no-subject"
        elif rule_id == "TST-002":
            basis, suffix = "threshold_not_met", "low-ratio"
        else:
            basis = "evidence_absent"
            suffix = "too-short" if fixture == "minimal" and rule_id == "DOC-002" else "missing"
        rules.append((rule_id, status, 0, available, basis))
        findings.append(f"{rule_id}.{suffix}")
    return rules, findings


def _assert_text(
    text: str,
    bounds: tuple[int, int],
    category_bounds: tuple[tuple[int, int], ...],
    rules: list[RuleRow],
    finding_codes: list[str],
    complete: bool,
) -> None:
    lower, upper = bounds
    assert f"Score: {lower}/100 (inconclusive: {upper - lower} points, upper bound {upper})" in text
    state = "complete" if complete else "INCOMPLETE (permission_denied)"
    assert f"\nScan: {state}\n" in text
    categories = []
    for line in _block(text, "Categories"):
        scores, counts = line.strip().split(" (upper bound ")
        title, score = scores.rsplit(maxsplit=1)
        categories.append((title, *_numbers(score), int(counts.split(",", 1)[0])))
    assert categories == [
        (title, low, maximum, high)
        for title, (low, high), maximum in zip(
            _CATEGORY_TITLES, category_bounds, _MAXIMA, strict=True
        )
    ]
    rows, bases = [], []
    for line in _block(text, "Rules"):
        fields = line.split()
        if fields[0] in _TEXT_STATUSES:
            rows.append((fields[1], _TEXT_STATUSES[fields[0]], *_numbers(fields[-1])))
        if fields[0] == "Basis:":
            bases.append(fields[1])
    assert [(*row, basis) for row, basis in zip(rows, bases, strict=True)] == rules
    assert [
        line.rsplit(", ", 1)[-1].removesuffix(")")
        for line in _block(text, "Findings")
        if line.lstrip().startswith("[")
    ] == finding_codes
    assert "Skips (0 shown of 0)" in text if complete else "Skips (1 shown of 1)" in text


def _assert_markdown(
    text: str,
    bounds: tuple[int, int],
    category_bounds: tuple[tuple[int, int], ...],
    rules: list[RuleRow],
    finding_codes: list[str],
    complete: bool,
) -> None:
    lower, upper = bounds
    assert f"| Score | {lower}/100 |" in text
    assert f"| Upper bound | {upper} |" in text
    state = "complete" if complete else r"INCOMPLETE \(permission\_denied\)"
    assert f"| Scan | {state} |" in text
    assert [
        (row[0], *_numbers(row[1]), int(row[2])) for row in _markdown_rows(text, "## Categories")
    ] == [
        (title, low, maximum, high)
        for title, (low, high), maximum in zip(
            _CATEGORY_TITLES, category_bounds, _MAXIMA, strict=True
        )
    ]
    assert [
        (row[0], row[2], *_numbers(row[3]), row[4]) for row in _markdown_rows(text, "## Rules")
    ] == rules
    assert [row[6] for row in _markdown_rows(text, "## Findings")] == finding_codes
    assert "Skips (0 shown of 0)" in text if complete else "Skips (1 shown of 1)" in text


def _assert_json(
    text: str,
    bounds: tuple[int, int],
    category_bounds: tuple[tuple[int, int], ...],
    rules: list[RuleRow],
    finding_codes: list[str],
    complete: bool,
) -> None:
    data = json.loads(text)
    validate_report(data)
    summary, scan = data["summary"], data["scan"]
    assert (summary["score"], summary["score_upper_bound"], summary["max_score"]) == (*bounds, 100)
    assert summary["scan_complete"] is complete
    assert scan["complete"] is complete
    assert scan["incomplete_reasons"] == ([] if complete else ["permission_denied"])
    assert scan["skipped"] == (
        []
        if complete
        else [
            {
                "path": "src/demo/extra.py",
                "reason": "permission_denied",
                "detail": "EACCES",
            }
        ]
    )
    assert scan["skipped_total"] == (0 if complete else 1)
    assert [
        (item["id"], item["score"], item["score"] + item["inconclusive_points"], item["max_points"])
        for item in data["categories"]
    ] == [
        (category, *pair, maximum)
        for category, pair, maximum in zip(_CATEGORY_IDS, category_bounds, _MAXIMA, strict=True)
    ]
    assert [
        (item["id"], item["status"], item["points"], item["weight"], item["basis"])
        for item in data["rules"]
    ] == rules
    assert [item["code"] for item in data["findings"]] == finding_codes


@pytest.mark.parametrize(
    ("fixture", "column", "tree", "bounds", "category_bounds"),
    FIXTURES,
    ids=[fixture[0] for fixture in FIXTURES],
)
@pytest.mark.parametrize(
    ("format_name", "suffix", "check"),
    [
        pytest.param("json", "json", _assert_json, marks=pytest.mark.trace("T-RPT-002"), id="json"),
        pytest.param("text", "txt", _assert_text, marks=pytest.mark.trace("T-RPT-003"), id="text"),
        pytest.param(
            "markdown", "md", _assert_markdown, marks=pytest.mark.trace("T-RPT-004"), id="markdown"
        ),
    ],
)
def test_approved_fixture_report(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsysbinary: pytest.CaptureFixture[bytes],
    fixture: str,
    column: int,
    tree: Tree,
    bounds: tuple[int, int],
    category_bounds: tuple[tuple[int, int], ...],
    format_name: str,
    suffix: str,
    check: CheckReport,
) -> None:
    """Use the public CLI, with a denied open only in AF-INCOMPLETE."""
    root = build(tmp_path / "repo", tree)
    complete = fixture != "incomplete"
    with monkeypatch.context() as faults:
        if not complete:
            prepare_audit(root, faults, unread=["src/demo/extra.py"])
        assert main(["scan", str(root), "--format", format_name]) == 0
        raw, stderr = capsysbinary.readouterr()
    assert raw.endswith(b"\n")
    assert not raw.endswith(b"\n\n")
    assert b"\r" not in raw
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert aws_access_key_id() not in text
    assert str(root) not in text
    literal = text.replace("\\", "")
    for limitation in (*range(1, 9), 16):
        assert f"L{limitation}." in literal
    expected, finding_codes = _expected_rules(fixture, column)
    check(text, bounds, category_bounds, expected, finding_codes, complete)
    assert b"scan incomplete (permission_denied)" in stderr if not complete else stderr == b""
    if fixture == "mixed":
        assert "Potential secret" in text
        assert "aws-access-key-id" in literal
        assert "config/settings.py" in literal
    assert raw == (GOLDEN / f"{fixture}.{suffix}").read_bytes()
