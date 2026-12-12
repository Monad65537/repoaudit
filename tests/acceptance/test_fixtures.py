"""Independent Phase 0 fixture calculations checked through the internal audit pipeline.

Each cell gives status (P, F or I) and the number of earned points. AF-EMPTY has
neither evidence nor subjects. AF-COMPLETE supplies every predicate in Plan Section 9.
AF-INCOMPLETE adds one unread source file, which affects secret and line-count checks.
The comments explain individual AF-MINIMAL and AF-MIXED decisions where applicable.
"""

import stat
from pathlib import Path

import pytest

from helpers import fs_caps
from helpers.audit_helpers import audit, prepare_audit, result
from helpers.fixture_repositories import complete_tree, mixed_tree
from helpers.repo_builder import Tree, build
from repoaudit.audit import AuditOutcome
from repoaudit.cli import main
from repoaudit.threshold import parse_threshold, threshold_met

# Rule ID, Empty, Minimal, Complete, Mixed, Incomplete.
RULE_EXPECTATIONS = (
    ("DOC-001", "F0", "P4", "P4", "P4", "P4"),  # root README
    ("DOC-002", "F0", "F0", "P2", "P2", "P2"),  # only mixed/complete READMEs are long
    ("DOC-003", "F0", "F0", "P3", "P3", "P3"),  # Installation heading
    ("DOC-004", "F0", "F0", "P3", "F0", "P3"),  # Usage only in complete/incomplete
    ("DOC-005", "F0", "F0", "P4", "F0", "P4"),  # MIT license only in complete/incomplete
    ("DOC-006", "F0", "F0", "P2", "P2", "P2"),  # nonempty changelog
    ("DOC-007", "F0", "F0", "P2", "F0", "P2"),  # contribution guide only in complete/incomplete
    ("STR-001", "F0", "F0", "P3", "P3", "P3"),  # ignore file has a pattern
    ("STR-002", "F0", "F0", "P4", "P4", "P4"),  # root pyproject.toml
    ("STR-003", "F0", "F0", "P2", "F0", "P2"),  # attributes only in complete/incomplete
    ("STR-004", "F0", "P2", "P2", "P2", "P2"),  # every known file is within the size limit
    ("STR-005", "F0", "P2", "P2", "P2", "P2"),  # all names are portable
    ("STR-006", "F0", "P2", "P2", "P2", "P2"),  # counts 0, 1, 7, 3, 7 respectively
    ("TST-001", "F0", "F0", "P6", "P6", "P6"),  # one test file in each larger fixture
    ("TST-002", "F0", "F0", "P4", "F0", "P4"),  # one test to 2, 11 and 3 source files
    ("TST-003", "F0", "F0", "P4", "F0", "P4"),  # pytest table only in complete/incomplete
    ("TST-004", "F0", "F0", "P4", "P4", "P4"),  # pytest signal in CI
    (
        "TST-005",
        "F0",
        "F0",
        "P2",
        "F0",
        "P2",
    ),  # --cov and coverage table only in complete/incomplete
    ("CI-001", "F0", "F0", "P5", "P5", "P5"),  # nonempty workflow
    ("CI-002", "F0", "F0", "P3", "P3", "P3"),  # Ruff signal in CI
    ("CI-003", "F0", "F0", "P3", "F0", "P3"),  # mixed uses a tag
    ("CI-004", "F0", "F0", "P2", "F0", "P2"),  # mixed pipes to bash
    ("CI-005", "F0", "F0", "P2", "F0", "P2"),  # build signal only in complete/incomplete
    ("SEC-001", "F0", "F0", "P4", "F0", "P4"),  # security policy only in complete/incomplete
    ("SEC-002", "F0", "P8", "P8", "F0", "I0"),  # mixed has a match; incomplete has an unread file
    ("SEC-003", "F0", "P4", "P4", "F0", "P4"),  # mixed contains .env
    ("SEC-004", "F0", "F0", "P2", "F0", "P2"),  # mixed lacks the required ignore pattern
    ("SEC-005", "F0", "F0", "P2", "F0", "P2"),  # Dependabot only in complete/incomplete
    ("MNT-001", "F0", "F0", "P3", "P3", "P3"),  # Ruff table
    ("MNT-002", "F0", "F0", "P1", "F0", "P1"),  # EditorConfig only in complete/incomplete
    ("MNT-003", "F0", "F0", "P1", "F0", "P1"),  # pre-commit only in complete/incomplete
    ("MNT-004", "F0", "F0", "P2", "F0", "P2"),  # uv.lock only in complete/incomplete
    ("MNT-005", "F0", "F0", "P2", "F0", "I0"),  # mixed has 1,200 lines; one source unread
    ("MNT-006", "F0", "F0", "P1", "F0", "P1"),  # mypy table only in complete/incomplete
)

CATEGORIES = ("documentation", "structure", "testing", "ci_cd", "security", "maintainability")
INCOMPLETE_CATEGORIES = ((20, 20), (15, 15), (20, 20), (15, 15), (12, 20), (8, 10))


@pytest.mark.parametrize(
    ("column", "tree", "category_bounds", "total"),
    [
        pytest.param(
            0, {}, ((0, 0),) * 6, (0, 0), id="AF-EMPTY", marks=pytest.mark.trace("T-ACC-001")
        ),
        pytest.param(
            1,
            {"README.md": "# Demo\n"},
            ((4, 4), (6, 6), (0, 0), (0, 0), (12, 12), (0, 0)),
            (22, 22),
            id="AF-MINIMAL",
            marks=pytest.mark.trace("T-ACC-002"),
        ),
        pytest.param(
            2,
            complete_tree(),
            ((20, 20), (15, 15), (20, 20), (15, 15), (20, 20), (10, 10)),
            (100, 100),
            id="AF-COMPLETE",
            marks=pytest.mark.trace("T-ACC-003"),
        ),
        pytest.param(
            3,
            mixed_tree(),
            ((11, 11), (13, 13), (10, 10), (8, 8), (0, 0), (3, 3)),
            (45, 45),
            id="AF-MIXED",
            marks=pytest.mark.trace("T-ACC-004"),
        ),
        pytest.param(
            4,
            complete_tree(incomplete=True),
            INCOMPLETE_CATEGORIES,
            (90, 100),
            id="AF-INCOMPLETE",
            marks=pytest.mark.trace("T-ACC-005"),
        ),
    ],
)
def test_fixture(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    column: int,
    tree: Tree,
    category_bounds: tuple[tuple[int, int], ...],
    total: tuple[int, int],
) -> None:
    """Real scan and reads; the incomplete case simulates permission denial at reader open."""
    root = build(tmp_path / "repo", tree)
    unread = ["src/demo/extra.py"] if column == 4 else []
    _assert_fixture(audit(root, monkeypatch, unread=unread), column, category_bounds, total)


@pytest.mark.trace("T-ACC-005")
def test_incomplete_fixture_with_real_read_denial(tmp_path: Path) -> None:
    """Real permission denial where chmod prevents access for this process."""
    fs_caps.require(fs_caps.permission_denial_skip_reason(tmp_path))
    root = build(tmp_path / "repo", complete_tree(incomplete=True))
    source = root / "src" / "demo" / "extra.py"
    old_mode = stat.S_IMODE(source.stat().st_mode)
    source.chmod(0)
    try:
        outcome = audit(root)
    finally:
        source.chmod(old_mode)
    _assert_fixture(outcome, 4, INCOMPLETE_CATEGORIES, (90, 100))


def _assert_fixture(
    outcome: AuditOutcome,
    column: int,
    category_bounds: tuple[tuple[int, int], ...],
    total: tuple[int, int],
) -> None:
    incomplete = column == 4
    scores = outcome.scores
    assert [(row.spec.id, row.status[0].upper() + str(row.points)) for row in outcome.results] == [
        (row[0], row[column + 1]) for row in RULE_EXPECTATIONS
    ]
    assert [(item.category, item.score, item.upper_bound) for item in scores.categories] == [
        (category, lower, upper)
        for category, (lower, upper) in zip(CATEGORIES, category_bounds, strict=True)
    ]
    assert (scores.score, scores.upper_bound) == total
    assert scores.inconclusive_points == total[1] - total[0]
    assert scores.max_score == 100
    assert outcome.scan_complete is (not incomplete)
    assert outcome.incomplete_reasons == (("permission_denied",) if incomplete else ())
    assert outcome.diagnostics == ()
    if incomplete:
        assert [(skip.path.display(), skip.reason) for skip in outcome.skips] == [
            ("src/demo/extra.py", "permission_denied"),
        ]
        assert result(outcome, "SEC-002").inconclusive_reasons == ("permission_denied",)
        assert result(outcome, "MNT-005").inconclusive_reasons == ("permission_denied",)
        assert threshold_met(scores.score, parse_threshold("90"))
        assert not threshold_met(scores.score, parse_threshold("90.5"))
    else:
        assert outcome.skips == ()


@pytest.mark.trace("T-SCO-004")
def test_unrelated_gap_in_a_conforming_tree_is_a_valid_outcome(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Simulated read denial of one unrelated file (I4 reachability review, Phase 5A).

    Manual calculation: AF-COMPLETE scores 100. ``notes.txt`` is neither documentation,
    source, test nor configuration evidence, so every rule keeps its AF-COMPLETE status
    except SEC-002, which is inconclusive (8 points) because the unread file could hold a
    secret. Expected: score 92, upper bound 100, delivered report, exit 0; no I4 defect.
    A wider gap (an unlistable directory) also makes the absence and measurement rules that
    could have evidence there inconclusive, which only lowers the score further.
    """
    root = build(tmp_path / "repo", {**complete_tree(), "notes.txt": "notes\n"})
    outcome = audit(root, monkeypatch, unread=["notes.txt"])
    statuses = {item.spec.id: item.status.value for item in outcome.results}
    assert {rule: status for rule, status in statuses.items() if status != "pass"} == {
        "SEC-002": "inconclusive"
    }
    assert (outcome.scores.score, outcome.scores.upper_bound) == (92, 100)
    assert not outcome.scan_complete
    assert [reason.value for reason in outcome.incomplete_reasons] == ["permission_denied"]
    with monkeypatch.context() as faults:
        prepare_audit(root, faults, unread=["notes.txt"])
        assert main(["scan", str(root), "--fail-under", "92"]) == 0
    assert "Score: 92/100" in capsys.readouterr().out
