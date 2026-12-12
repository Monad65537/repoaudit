"""Documentation rules DOC-001 to DOC-007. Links, offline files, unlisted directories and
read failures are simulated with ``helpers.audit_helpers`` fault injection."""

from pathlib import Path

import pytest

from helpers.audit_helpers import (
    ABSENT,
    NOT_INSPECTABLE,
    PASS,
    PREREQ_FAILED,
    PREREQ_INCONCLUSIVE,
    audit,
    codes,
    located,
    reasons,
    result,
    verdict,
)
from helpers.repo_builder import build

LONG = "word " * 75  # 300 non-whitespace characters
LICENSE_TEXT = "Permission is hereby granted " * 5


def run(tmp_path: Path, tree: dict, monkeypatch: pytest.MonkeyPatch | None = None, **faults):
    return audit(build(tmp_path / "repo", tree), monkeypatch, **faults)


# --- DOC-001 -----------------------------------------------------------------------------------


@pytest.mark.trace("T-RUL-DOC-001")
@pytest.mark.parametrize("name", ["README.md", "readme", "Readme.rst", "README.org"])
def test_doc_001_passes_for_any_readme_variant(tmp_path: Path, name: str) -> None:
    outcome = run(tmp_path, {name: "x"})
    assert verdict(outcome, "DOC-001") == PASS
    assert result(outcome, "DOC-001").evidence == (name,)


@pytest.mark.trace("T-RUL-DOC-001")
def test_doc_001_fails_without_readme_and_ignores_nested_ones(tmp_path: Path) -> None:
    outcome = run(tmp_path, {"docs": {"README.md": "x"}, "README.html": "x", "README": {}})
    assert verdict(outcome, "DOC-001") == ABSENT
    assert codes(outcome, "DOC-001") == ["DOC-001.missing"]
    for rule_id in ("DOC-002", "DOC-003", "DOC-004"):
        assert verdict(outcome, rule_id) == PREREQ_FAILED
        assert codes(outcome, rule_id) == [f"{rule_id}.prerequisite"]


@pytest.mark.trace("T-RUL-DOC-001", "T-LNK-008")
def test_doc_001_link_candidate_is_inconclusive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulated link: never followed, never treated as absence."""
    outcome = run(tmp_path, {"README.md": "x"}, monkeypatch, links=["README.md"])
    assert verdict(outcome, "DOC-001") == NOT_INSPECTABLE
    assert reasons(outcome, "DOC-001") == ("link_not_followed",)
    for rule_id in ("DOC-002", "DOC-003", "DOC-004"):
        assert verdict(outcome, rule_id) == PREREQ_INCONCLUSIVE
        assert reasons(outcome, rule_id) == ("prerequisite_inconclusive",)


@pytest.mark.trace("T-RUL-DOC-001", "T-LNK-008")
def test_doc_001_regular_candidate_wins_over_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outcome = run(tmp_path, {"README.md": "x", "README.rst": "y"}, monkeypatch, links=["README.md"])
    assert verdict(outcome, "DOC-001") == PASS
    assert result(outcome, "DOC-001").evidence == ("README.rst",)


@pytest.mark.trace("T-RUL-DOC-001")
def test_doc_001_offline_candidate_and_unlisted_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outcome = run(tmp_path, {"README.md": "x"}, monkeypatch, offline=["README.md"])
    assert reasons(outcome, "DOC-001") == ("offline_file",)
    monkeypatch.undo()
    outcome = run(tmp_path / "b", {"README.md": "x"}, monkeypatch, unlisted=["."])
    assert reasons(outcome, "DOC-001") == ("permission_denied",)


@pytest.mark.trace("T-RUL-DOC-001")
def test_doc_001_unrelated_gap_does_not_matter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outcome = run(tmp_path, {"src": {"a.py": "1"}}, monkeypatch, unlisted=["src"])
    assert verdict(outcome, "DOC-001") == ABSENT


@pytest.mark.trace("T-RUL-DOC-001")
def test_primary_readme_selection(tmp_path: Path) -> None:
    """The preferred extension decides, not the sort order (README.md over README)."""
    outcome = run(tmp_path, {"README": "short", "README.md": LONG, "README.txt": "short"})
    assert verdict(outcome, "DOC-002") == PASS
    assert result(outcome, "DOC-002").evidence == ("README.md",)


# --- DOC-002 -----------------------------------------------------------------------------------


@pytest.mark.trace("T-RUL-DOC-002")
@pytest.mark.parametrize(("count", "expected"), [(300, PASS), (299, ABSENT)])
def test_doc_002_threshold(tmp_path: Path, count: int, expected: tuple) -> None:
    text = "\n".join(["x" * 100] * (count // 100)) + " \t\n" + "y" * (count % 100)
    outcome = run(tmp_path, {"README.md": text})
    assert verdict(outcome, "DOC-002") == expected
    if expected == ABSENT:
        assert located(outcome, "DOC-002") == [("DOC-002.too-short", "README.md", None)]
        assert "299" in result(outcome, "DOC-002").findings[0].message


@pytest.mark.trace("T-RUL-DOC-002", "T-RD-010")
@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (b"\xe9t\xe9 " * 100, "unsupported_encoding"),
        (b"\x00\x01binary" * 50, "binary_content"),
    ],
)
def test_doc_002_to_004_undecodable_readme(tmp_path: Path, content: bytes, reason: str) -> None:
    outcome = run(tmp_path, {"README.md": content})
    assert verdict(outcome, "DOC-001") == PASS
    for rule_id in ("DOC-002", "DOC-003", "DOC-004"):
        assert verdict(outcome, rule_id) == NOT_INSPECTABLE
        assert reasons(outcome, rule_id) == (reason,)


@pytest.mark.trace("T-RUL-DOC-002", "T-RD-010")
def test_doc_002_unreadable_and_oversized_readme(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from repoaudit.limits import ScanLimits

    outcome = run(tmp_path, {"README.md": LONG}, monkeypatch, unread=["README.md"])
    assert reasons(outcome, "DOC-002") == ("permission_denied",)
    monkeypatch.undo()
    limits = ScanLimits(max_file_bytes=100, binary_sniff_bytes=10, max_total_read_bytes=1000)
    outcome = audit(build(tmp_path / "big", {"README.md": LONG}), limits=limits)
    assert reasons(outcome, "DOC-002") == ("file_too_large",)


@pytest.mark.trace("T-RD-010")
def test_utf16_readme_is_decoded(tmp_path: Path) -> None:
    outcome = run(tmp_path, {"README.md": ("# Installation\n" + LONG).encode("utf-16")})
    assert verdict(outcome, "DOC-002") == PASS
    assert verdict(outcome, "DOC-003") == PASS


# --- DOC-003 and DOC-004 -----------------------------------------------------------------------


@pytest.mark.trace("T-RUL-DOC-003")
@pytest.mark.parametrize(
    "readme",
    [
        "# Installation\n",
        "Getting started\n===\n",
        "= Set up\n",
        "* Installing\n",
        "<h2>Install</h2>\n",
    ],
)
def test_doc_003_heading_styles(tmp_path: Path, readme: str) -> None:
    assert verdict(run(tmp_path, {"README.md": readme}), "DOC-003") == PASS


@pytest.mark.trace("T-RUL-DOC-003")
@pytest.mark.parametrize(
    "readme",
    ["Install with pip.\n", "```\n# Installation\n```\n", "    # Installation\n", ""],
)
def test_doc_003_fails_without_heading(tmp_path: Path, readme: str) -> None:
    outcome = run(tmp_path, {"README.md": readme})
    assert verdict(outcome, "DOC-003") == ABSENT
    assert located(outcome, "DOC-003") == [("DOC-003.missing", "README.md", None)]


@pytest.mark.trace("T-RUL-DOC-004")
@pytest.mark.parametrize(
    ("heading", "expected"),
    [("Usage", PASS), ("Examples", PASS), ("Quick start", PASS), ("Tutorial", PASS),
     ("Install", ABSENT), ("Usages", ABSENT)],
)  # fmt: skip
def test_doc_004_keywords(tmp_path: Path, heading: str, expected: tuple) -> None:
    assert verdict(run(tmp_path, {"README.md": f"## {heading}\n"}), "DOC-004") == expected


@pytest.mark.trace("T-RUL-DOC-004")
def test_doc_003_004_prerequisite_fail(tmp_path: Path) -> None:
    outcome = run(tmp_path, {"docs": {"usage.md": "# Usage\n"}})
    assert verdict(outcome, "DOC-003") == PREREQ_FAILED
    assert verdict(outcome, "DOC-004") == PREREQ_FAILED
    assert result(outcome, "DOC-004").summary == "Prerequisite DOC-001 is not satisfied."


# --- DOC-005 -----------------------------------------------------------------------------------


@pytest.mark.trace("T-RUL-DOC-005")
@pytest.mark.parametrize(
    "name", ["LICENSE", "licence.md", "COPYING", "UNLICENSE.txt", "LICENSE-MIT"]
)
def test_doc_005_name_variants(tmp_path: Path, name: str) -> None:
    assert verdict(run(tmp_path, {name: LICENSE_TEXT}), "DOC-005") == PASS


@pytest.mark.trace("T-RUL-DOC-005")
@pytest.mark.parametrize(("count", "expected"), [(100, PASS), (99, ABSENT)])
def test_doc_005_threshold(tmp_path: Path, count: int, expected: tuple) -> None:
    outcome = run(tmp_path, {"LICENSE": "a b\n" * (count // 2) + "c" * (count % 2)})
    assert verdict(outcome, "DOC-005") == expected
    if expected == ABSENT:
        assert codes(outcome, "DOC-005") == ["DOC-005.too-short"]


@pytest.mark.trace("T-RUL-DOC-005", "T-RD-010")
def test_doc_005_missing_empty_and_inconclusive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert codes(run(tmp_path / "a", {"README": "x"}), "DOC-005") == ["DOC-005.missing"]
    assert codes(run(tmp_path / "b", {"LICENSE": ""}), "DOC-005") == ["DOC-005.too-short"]
    outcome = run(tmp_path / "c", {"LICENSE": b"\xe9" * 200})
    assert reasons(outcome, "DOC-005") == ("unsupported_encoding",)
    outcome = run(tmp_path / "d", {"LICENSE": LICENSE_TEXT}, monkeypatch, links=["LICENSE"])
    assert reasons(outcome, "DOC-005") == ("link_not_followed",)
    # A short regular license does not decide the rule while another candidate is unread.
    outcome = run(
        tmp_path / "e", {"LICENSE": "MIT", "COPYING": LICENSE_TEXT}, monkeypatch, unread=["COPYING"]
    )
    assert reasons(outcome, "DOC-005") == ("permission_denied",)


# --- DOC-006 and DOC-007 -----------------------------------------------------------------------


@pytest.mark.trace("T-RUL-DOC-006")
@pytest.mark.parametrize(
    "tree",
    [{"CHANGELOG.md": "x"}, {"docs": {"HISTORY.rst": "x"}}, {"Docs": {"news": "x"}}],
)
def test_doc_006_locations(tmp_path: Path, tree: dict) -> None:
    assert verdict(run(tmp_path, tree), "DOC-006") == PASS


@pytest.mark.trace("T-RUL-DOC-006", "T-RD-010")
def test_doc_006_empty_nested_and_gaps(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert verdict(run(tmp_path / "a", {"CHANGELOG.md": ""}), "DOC-006") == ABSENT
    assert verdict(run(tmp_path / "b", {"src": {"CHANGELOG.md": "x"}}), "DOC-006") == ABSENT
    outcome = run(tmp_path / "c", {"docs": {"CHANGELOG.md": "x"}}, monkeypatch, unlisted=["docs"])
    assert verdict(outcome, "DOC-006") == NOT_INSPECTABLE
    assert reasons(outcome, "DOC-006") == ("permission_denied",)
    outcome = run(tmp_path / "d", {"docs": {"x": "1"}}, monkeypatch, links=["docs"])
    assert reasons(outcome, "DOC-006") == ("link_not_followed",)
    # Evidence in the root decides the rule even though docs/ is not inspectable.
    outcome = run(
        tmp_path / "e", {"CHANGES": "x", "docs": {"a": "1"}}, monkeypatch, unlisted=["docs"]
    )
    assert verdict(outcome, "DOC-006") == PASS


@pytest.mark.trace("T-RUL-DOC-007")
@pytest.mark.parametrize(
    ("tree", "expected"),
    [
        ({"CONTRIBUTING.md": "x"}, PASS),
        ({"docs": {"contributing.rst": "x"}}, PASS),
        ({".github": {"CONTRIBUTING": "x"}}, PASS),
        ({".github": {"CONTRIBUTING.md": ""}}, ABSENT),
        ({".gitlab": {"CONTRIBUTING.md": "x"}}, ABSENT),
        ({"CONTRIBUTING.html": "x"}, ABSENT),
    ],
)
def test_doc_007_locations(tmp_path: Path, tree: dict, expected: tuple) -> None:
    assert verdict(run(tmp_path, tree), "DOC-007") == expected


def test_documentation_findings_carry_no_content(tmp_path: Path) -> None:
    marker = "UNIQUE-README-MARKER"
    outcome = run(tmp_path, {"README.md": marker, "LICENSE": marker})
    for rule_id in ("DOC-002", "DOC-003", "DOC-004", "DOC-005"):
        assert marker not in repr(result(outcome, rule_id))


@pytest.mark.trace("T-RUL-DOC-003", "T-RUL-DOC-004")
def test_long_html_headings_supply_documentation_evidence(tmp_path: Path) -> None:
    readme = "<h2 data-x='" + "a" * 300 + "'>" + "b" * 1100 + " Installation</h2>\n"
    readme += "<h2>" + "c" * 1500 + " Usage</h2>\n"
    outcome = run(tmp_path, {"README.md": readme})
    assert verdict(outcome, "DOC-003") == PASS
    assert verdict(outcome, "DOC-004") == PASS


@pytest.mark.trace("T-RUL-DOC-007")
def test_contribution_search_is_scoped_to_relevant_locations(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Simulated directory listing denial with and without affirmative root evidence."""
    root = build(tmp_path / "repo", {".github": {}, "private": {}})
    with monkeypatch.context() as faults:
        assert verdict(audit(root, faults, unlisted=["private"]), "DOC-007") == ABSENT
    with monkeypatch.context() as faults:
        outcome = audit(root, faults, unlisted=[".github"])
    assert verdict(outcome, "DOC-007") == NOT_INSPECTABLE
    assert reasons(outcome, "DOC-007") == ("permission_denied",)
    (root / "CONTRIBUTING.md").write_bytes(b"x")
    assert verdict(audit(root, monkeypatch, unlisted=[".github"]), "DOC-007") == PASS
