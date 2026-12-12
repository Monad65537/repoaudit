"""Repository structure rules STR-001 to STR-006. Links, offline files, unlisted
directories and read failures are simulated with ``helpers.audit_helpers``."""

from pathlib import Path

import pytest

from helpers import fs_caps
from helpers.audit_helpers import (
    ABSENT,
    NO_SUBJECT,
    NO_VIOLATION,
    NOT_INSPECTABLE,
    NOT_MET,
    PASS,
    VIOLATION,
    WITHIN,
    audit,
    codes,
    located,
    reasons,
    result,
    synthetic_audit,
    verdict,
)
from helpers.repo_builder import build
from repoaudit.limits import ScanLimits
from repoaudit.paths import RelPath


def run(tmp_path: Path, tree: dict, monkeypatch: pytest.MonkeyPatch | None = None, **kw):
    return audit(build(tmp_path / "repo", tree), monkeypatch, **kw)


# --- STR-001 and STR-003 -------------------------------------------------------------------


@pytest.mark.trace("T-RUL-STR-001")
@pytest.mark.parametrize(
    ("content", "expected", "code"),
    [
        ("__pycache__/\n", PASS, None),
        ("# comment\n   \n  build/  \n", PASS, None),
        ("# only a comment\n\n   \n", ABSENT, "STR-001.no-patterns"),
        ("", ABSENT, "STR-001.no-patterns"),
    ],
)
def test_str_001(tmp_path: Path, content: str, expected: tuple, code: str | None) -> None:
    outcome = run(tmp_path, {".gitignore": content})
    assert verdict(outcome, "STR-001") == expected
    if code:
        assert located(outcome, "STR-001") == [(code, ".gitignore", None)]


@pytest.mark.trace("T-RUL-STR-001")
def test_str_001_missing_and_inconclusive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    outcome = run(tmp_path / "a", {"src": {".gitignore": "x"}})
    assert codes(outcome, "STR-001") == ["STR-001.missing"]
    assert verdict(outcome, "SEC-004") == ("fail", "prerequisite_failed")
    outcome = run(tmp_path / "b", {".gitignore": "x\n"}, monkeypatch, links=[".gitignore"])
    assert reasons(outcome, "STR-001") == ("link_not_followed",)
    assert reasons(outcome, "SEC-004") == ("prerequisite_inconclusive",)
    outcome = run(tmp_path / "c", {".gitignore": b"\xff\xfe\xfa"})
    assert verdict(outcome, "STR-001") == NOT_INSPECTABLE
    outcome = run(tmp_path / "d", {".gitignore": "x\n"}, monkeypatch, unread=[".gitignore"])
    assert reasons(outcome, "STR-001") == ("permission_denied",)


@pytest.mark.trace("T-RUL-STR-003")
@pytest.mark.parametrize(
    ("tree", "expected", "code"),
    [
        ({".gitattributes": "* text=auto eol=lf\n"}, PASS, None),
        ({".GitAttributes": "*.png binary\n"}, PASS, None),
        ({".gitattributes": "# nothing\n"}, ABSENT, "STR-003.no-rules"),
        ({}, ABSENT, "STR-003.missing"),
    ],
)
def test_str_003(tmp_path: Path, tree: dict, expected: tuple, code: str | None) -> None:
    outcome = run(tmp_path, tree)
    assert verdict(outcome, "STR-003") == expected
    if code:
        assert codes(outcome, "STR-003") == [code]


# --- STR-002 -----------------------------------------------------------------------------------


@pytest.mark.trace("T-RUL-STR-002")
@pytest.mark.parametrize(
    "name",
    ["pyproject.toml", "package.json", "Cargo.toml", "go.mod", "pom.xml", "build.gradle.kts",
     "demo.gemspec", "App.csproj", "Solution.sln", "CMakeLists.txt", "DESCRIPTION", "flake.nix"],
)  # fmt: skip
def test_str_002_manifest_families(tmp_path: Path, name: str) -> None:
    assert verdict(run(tmp_path, {name: ""}), "STR-002") == PASS


@pytest.mark.trace("T-RUL-STR-002")
def test_str_002_nested_manifest_does_not_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outcome = run(tmp_path / "a", {"pkg": {"pyproject.toml": "[project]\n"}})
    assert codes(outcome, "STR-002") == ["STR-002.missing"]
    outcome = run(tmp_path / "b", {"go.mod": "x"}, monkeypatch, offline=["go.mod"])
    assert reasons(outcome, "STR-002") == ("offline_file",)


# --- STR-004 -----------------------------------------------------------------------------------


@pytest.mark.trace("T-RUL-STR-004")
@pytest.mark.parametrize(("size", "expected"), [(100, NO_VIOLATION), (101, VIOLATION)])
def test_str_004_boundary(tmp_path: Path, size: int, expected: tuple) -> None:
    limits = ScanLimits(large_file_bytes=100)
    outcome = audit(
        build(tmp_path / "repo", {"a.bin": b"\x00" * size, "b.txt": "x"}), limits=limits
    )
    assert verdict(outcome, "STR-004") == expected
    if expected == VIOLATION:
        assert located(outcome, "STR-004") == [("STR-004.large-file", "a.bin", None)]
        assert f"{size} bytes" in result(outcome, "STR-004").findings[0].message


@pytest.mark.trace("T-RUL-STR-004")
def test_str_004_no_subject_and_inconclusive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert verdict(run(tmp_path / "a", {"empty": {}}), "STR-004") == NO_SUBJECT
    outcome = run(tmp_path / "b", {"a.txt": "x", "d": {"b": "y"}}, monkeypatch, unlisted=["d"])
    assert verdict(outcome, "STR-004") == NOT_INSPECTABLE
    monkeypatch.undo()
    outcome = run(tmp_path / "c", {"a.txt": "x", "b.dat": "y"}, monkeypatch, offline=["b.dat"])
    assert reasons(outcome, "STR-004") == ("offline_file",)
    # A violation is confirmed regardless of gaps elsewhere.
    monkeypatch.undo()
    outcome = audit(
        build(tmp_path / "d", {"a.bin": b"\x00" * 20, "d": {"x": "1"}}),
        monkeypatch,
        unlisted=["d"],
        limits=ScanLimits(large_file_bytes=10),
    )
    assert verdict(outcome, "STR-004") == VIOLATION


def test_str_004_unread_file_does_not_matter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sizes come from lstat; a read failure is not a traversal gap."""
    outcome = run(tmp_path, {"a.txt": "x"}, monkeypatch, unread=["a.txt"])
    assert verdict(outcome, "STR-004") == NO_VIOLATION


# --- STR-005 -----------------------------------------------------------------------------------


@pytest.mark.trace("T-RUL-STR-005")
@pytest.mark.parametrize(
    ("name", "code"),
    [
        ("a:b.txt", "STR-005.reserved-character"),
        ("what?.md", "STR-005.reserved-character"),
        ("tab\there", "STR-005.reserved-character"),
        ("CON", "STR-005.reserved-name"),
        ("nul.txt", "STR-005.reserved-name"),
        ("Com1.tar.gz", "STR-005.reserved-name"),
        ("LPT¹", "STR-005.reserved-name"),
        ("trailing.", "STR-005.trailing-character"),
        ("trailing ", "STR-005.trailing-character"),
    ],
)
def test_str_005_violations(tmp_path: Path, name: str, code: str) -> None:
    fs_caps.require(fs_caps.name_skip_reason(tmp_path, name))
    outcome = run(tmp_path, {name: "x", "ok.txt": "y"})
    assert verdict(outcome, "STR-005") == VIOLATION
    assert code in codes(outcome, "STR-005")


@pytest.mark.trace("T-RUL-STR-005")
@pytest.mark.parametrize(
    ("name", "code"),
    [
        ("a:b.txt", "STR-005.reserved-character"),
        ("what?.md", "STR-005.reserved-character"),
        ("pipe|name", "STR-005.reserved-character"),
        ("tab\there", "STR-005.reserved-character"),
        ("trailing.", "STR-005.trailing-character"),
        ("trailing ", "STR-005.trailing-character"),
        ("COM\u00b3.log", "STR-005.reserved-name"),
    ],
)
def test_str_005_violations_simulated(tmp_path: Path, name: str, code: str) -> None:
    """Simulated inventory: names that this file system may reject are checked by name."""
    outcome = synthetic_audit(tmp_path / "repo", links=[name, "ok"])
    assert verdict(outcome, "STR-005") == VIOLATION
    assert located(outcome, "STR-005") == [(code, RelPath((name,)).display(), None)]
    assert all(character.isprintable() for character in located(outcome, "STR-005")[0][1])


@pytest.mark.trace("T-RUL-STR-005")
def test_str_005_case_collision_simulated(tmp_path: Path) -> None:
    """Simulated inventory: case variants and an NFC name collision are violations."""
    outcome = synthetic_audit(
        tmp_path / "repo",
        links=["README", "Readme", "\u00e9t\u00e9"],
        skips=[("\u00e9t\u00e9", "name_collision")],
    )
    assert located(outcome, "STR-005") == [
        ("STR-005.case-collision", "Readme", None),
        ("STR-005.case-collision", "\u00e9t\u00e9", None),
    ]
    # The collision gap leaves the scan incomplete for whole-tree rules.
    assert reasons(outcome, "SEC-002") == ("name_collision",)
    assert outcome.scan_complete is False


@pytest.mark.trace("T-RUL-STR-005")
@pytest.mark.parametrize("name", ["console.txt", "COM10", "auxiliary", ".hidden", "a.b.c"])
def test_str_005_allowed_names(tmp_path: Path, name: str) -> None:
    assert verdict(run(tmp_path, {name: "x"}), "STR-005") == NO_VIOLATION


@pytest.mark.trace("T-RUL-STR-005")
def test_str_005_case_collision(tmp_path: Path) -> None:
    """Real case collision; skipped on case-insensitive file systems."""
    reason = "the file system is case-insensitive; Readme and README cannot coexist"
    fs_caps.require(None if fs_caps.case_sensitive(tmp_path) else reason)
    outcome = run(tmp_path, {"README": "a", "Readme": "b", "dir": {"x": "1", "X": "2"}})
    assert located(outcome, "STR-005") == [
        ("STR-005.case-collision", "Readme", None),
        ("STR-005.case-collision", "dir/x", None),
    ]


@pytest.mark.trace("T-RUL-STR-005")
def test_str_005_directories_are_subjects_and_gaps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert verdict(run(tmp_path / "a", {"aux": {}}), "STR-005") == VIOLATION
    assert verdict(run(tmp_path / "b", {}), "STR-005") == NO_SUBJECT
    outcome = run(tmp_path / "c", {"a": "1", "d": {"x": "1"}}, monkeypatch, unlisted=["d"])
    assert verdict(outcome, "STR-005") == NOT_INSPECTABLE
    monkeypatch.undo()
    outcome = run(tmp_path / "e", {"a": "1", "b": "2"}, monkeypatch, unknown=["b"])
    assert reasons(outcome, "STR-005") == ("permission_denied",)


# --- STR-006 -----------------------------------------------------------------------------------


@pytest.mark.trace("T-RUL-STR-006")
@pytest.mark.parametrize(
    ("count", "expected"), [(0, NO_SUBJECT), (1, WITHIN), (30, WITHIN), (31, NOT_MET)]
)
def test_str_006_boundaries(tmp_path: Path, count: int, expected: tuple) -> None:
    tree: dict = {f"f{i:02}.txt": "x" for i in range(count)}
    tree.update({".hidden": "x", ".env.example": "x", "dir": {"a": "1"}})
    outcome = run(tmp_path, tree)
    assert verdict(outcome, "STR-006") == expected
    if expected == NOT_MET:
        assert codes(outcome, "STR-006") == ["STR-006.cluttered"]
        assert "31" in result(outcome, "STR-006").findings[0].message
    if expected == NO_SUBJECT:
        assert codes(outcome, "STR-006") == ["STR-006.no-subject"]


@pytest.mark.trace("T-RUL-STR-006")
def test_str_006_inconclusive_cases(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    outcome = run(tmp_path / "a", {"a": "1"}, monkeypatch, unlisted=["."])
    assert verdict(outcome, "STR-006") == NOT_INSPECTABLE
    monkeypatch.undo()
    outcome = run(tmp_path / "b", {"a": "1", "b": "2"}, monkeypatch, offline=["b"])
    assert reasons(outcome, "STR-006") == ("offline_file",)
    monkeypatch.undo()
    # Gaps below the root and hidden offline files do not matter.
    outcome = run(
        tmp_path / "c", {"a": "1", ".b": "2", "d": {"x": "1"}}, monkeypatch,
        offline=[".b"], unlisted=["d"],
    )  # fmt: skip
    assert verdict(outcome, "STR-006") == WITHIN


def test_str_006_directory_entry_limit_on_root(tmp_path: Path) -> None:
    limits = ScanLimits(max_directory_entries=3)
    outcome = audit(build(tmp_path / "repo", {f"f{i}": "x" for i in range(5)}), limits=limits)
    assert verdict(outcome, "STR-006") == NOT_INSPECTABLE
    assert reasons(outcome, "STR-006") == ("directory_entry_limit",)


@pytest.mark.trace("T-RUL-STR-003")
def test_str_003_unread_attributes_are_not_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulated open failure and an unrelated unlisted subtree."""
    root = build(tmp_path / "repo", {".gitattributes": "* text=auto\n", "other": {}})
    with monkeypatch.context() as faults:
        outcome = audit(root, faults, unread=[".gitattributes"])
    assert verdict(outcome, "STR-003") == NOT_INSPECTABLE
    assert reasons(outcome, "STR-003") == ("permission_denied",)
    assert verdict(audit(root, monkeypatch, unlisted=["other"]), "STR-003") == PASS


@pytest.mark.trace("T-RUL-STR-005")
def test_str_005_reports_one_violation_per_name_and_skips_exclusions(tmp_path: Path) -> None:
    """A synthetic link covers multiple defects in a name the host may reject."""
    outcome = synthetic_audit(tmp_path / "simulated", links=["AUX.?"])
    assert located(outcome, "STR-005") == [("STR-005.reserved-character", "AUX.?", None)]
    outcome = run(tmp_path / "real", {"node_modules": {"x": ""}, ".git": {"HEAD": "x"}})
    assert verdict(outcome, "STR-005") == NO_SUBJECT


@pytest.mark.trace("T-RUL-STR-006")
def test_str_006_hidden_metadata_failure_does_not_change_measurement(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Simulated per-entry metadata failure for a visible or hidden name."""
    root = build(tmp_path / "repo", {"visible": "x", ".hidden": "x"})
    with monkeypatch.context() as faults:
        hidden = audit(root, faults, unknown=[".hidden"])
    assert verdict(hidden, "STR-006") == WITHIN
    assert not hidden.scan_complete
    assert verdict(audit(root, monkeypatch, unknown=["visible"]), "STR-006") == NOT_INSPECTABLE
