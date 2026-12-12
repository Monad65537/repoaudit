"""Fact extraction: names, coverage, headings and CI line heuristics (Sections 6.7, 7.5,
7.6 and Appendices A and B)."""

import time
from pathlib import Path

import pytest

from helpers.audit_helpers import prepare_audit
from helpers.repo_builder import build
from repoaudit.facts import names
from repoaudit.facts.ci import (
    ReferenceKind,
    ci_line_facts,
    classify_reference,
    non_comment_lines,
    text_lines,
)
from repoaudit.facts.coverage import Coverage, LocationState
from repoaudit.facts.documents import (
    INSTALLATION_HEADING,
    USAGE_HEADING,
    has_heading,
    headings,
    non_whitespace_count,
)
from repoaudit.models import Entry, EntryKind, Inventory, Issue, ScanStatistics, Skip, SkipReason
from repoaudit.paths import RelPath, validate_root
from repoaudit.scanner import scan

SHA = "0123456789abcdef0123456789abcdef01234567"


# --- names -----------------------------------------------------------------------------------


@pytest.mark.trace("T-PTH-004")
@pytest.mark.parametrize(
    ("predicate", "name", "expected"),
    [
        (names.is_readme, "README.md", True),
        (names.is_readme, "readme", True),
        (names.is_readme, "ReadMe.RST", True),
        (names.is_readme, "README.html", False),
        (names.is_readme, "README-dev.md", False),
        (names.is_license, "LICENSE-MIT", True),
        (names.is_license, "COPYING.txt", True),
        (names.is_license, "license.adoc", False),
        (names.is_changelog, "RELEASE_NOTES.md", True),
        (names.is_changelog, "news", True),
        (names.is_manifest, "Demo.CSPROJ", True),
        (names.is_manifest, "pyproject.toml.bak", False),
        (names.is_sensitive, ".env", True),
        (names.is_sensitive, ".env.production", True),
        (names.is_sensitive, ".env.example", False),
        (names.is_sensitive, ".ENV.Sample", False),
        (names.is_sensitive, "server.PEM", True),
        (names.is_sensitive, "environment.py", False),
        (names.is_lockfile, "pylock.dev.toml", True),
        (names.is_requirements_file, "requirements-dev.txt", True),
        (names.is_requirements_file, "dev-requirements.txt", False),
        (names.is_test_config, ".mocharc.yml", True),
        (names.is_pre_commit_config, ".pre-commit-config.yaml", True),
    ],
)
def test_recognized_names_are_case_insensitive(predicate, name: str, expected: bool) -> None:
    assert predicate(name) is expected


@pytest.mark.parametrize(
    ("parts", "source", "test"),
    [
        (("src", "app.py"), True, False),
        (("src", "app.min.js"), False, False),
        (("tests", "helpers.py"), True, True),
        (("Tests", "__init__.py"), True, True),
        (("pkg", "test_core.py"), True, True),
        (("pkg", "core_test.go"), True, True),
        (("web", "button.spec.tsx"), True, True),
        (("web", "button.spec.css"), False, False),
        (("FooTest.java",), True, True),
        (("testdata", "x.py"), True, False),
        (("tests", "data.json"), False, False),
        ((".py",), False, False),
    ],
)
def test_source_and_test_classification(parts: tuple[str, ...], source: bool, test: bool) -> None:
    path = RelPath(parts)
    assert names.is_source(path) is source
    assert names.is_test(path) is test


def test_readme_preference_order() -> None:
    ranked = sorted(["README", "README.txt", "README.rst", "README.md"], key=names.readme_rank)
    assert ranked == ["README.md", "README.rst", "README.txt", "README"]


# --- coverage --------------------------------------------------------------------------------


def coverage_of(root: Path, monkeypatch: pytest.MonkeyPatch | None = None, **faults) -> Coverage:
    return Coverage.of(scan(prepare_audit(root, monkeypatch, **faults)))


def test_location_states(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = build(
        tmp_path / "repo",
        {
            "docs": {"a.md": "a"},
            "Docs2": {},
            "file": "x",
            "node_modules": {"x.js": "1"},
            "broken": {"y": "1"},
        },
    )
    coverage = coverage_of(root, monkeypatch, unlisted=["broken"])
    assert coverage.location(["docs"]).state is LocationState.LISTED
    assert coverage.location(["DOCS"]).directories == (RelPath(("docs",)),)
    assert coverage.location(["missing"]).state is LocationState.ABSENT
    assert coverage.location(["file", "x"]).state is LocationState.ABSENT
    assert coverage.location(["node_modules"]).state is LocationState.EXCLUDED
    broken = coverage.location(["broken"])
    assert (broken.state, broken.issues) == (
        LocationState.NOT_INSPECTABLE,
        (Issue.PERMISSION_DENIED,),
    )
    assert coverage.location(["broken", "deeper"]).state is LocationState.NOT_INSPECTABLE
    assert not coverage.tree_listing_complete
    assert coverage.tree_issues() == (Issue.PERMISSION_DENIED,)


def test_unlisted_root_makes_every_location_not_inspectable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = build(tmp_path / "repo", {"README.md": "x"})
    coverage = coverage_of(root, monkeypatch, unlisted=["."])
    assert coverage.location([]).state is LocationState.NOT_INSPECTABLE
    candidates = coverage.candidates([], names.is_readme)
    assert (candidates.files, candidates.issues) == ((), (Issue.PERMISSION_DENIED,))


def test_candidates_distinguish_links_offline_and_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulated link, offline and lstat-failure entries."""
    root = build(
        tmp_path / "repo",
        {"README.md": "x", "README.rst": "y", "README.txt": "z", "README": "w", "a.py": "1"},
    )
    coverage = coverage_of(
        root, monkeypatch, links=["README.rst"], offline=["README.txt"], unknown=["README"]
    )
    found = coverage.candidates([], names.is_readme)
    assert [entry.path.name for entry in found.files] == ["README.md"]
    assert found.issues == (
        Issue.OFFLINE_FILE,
        Issue.PERMISSION_DENIED,
        Issue.LINK_NOT_FOLLOWED,
    )
    assert coverage.content_gap_issues(lambda path: True) == (Issue.OFFLINE_FILE,)
    assert coverage.content_gap_issues(names.is_source) == ()
    assert list(coverage.unknown) == [RelPath(("README",))]


def test_unrelated_gaps_do_not_affect_a_location(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = build(tmp_path / "repo", {"docs": {"x.md": "x"}, "other": {"y": "y"}})
    coverage = coverage_of(root, monkeypatch, unlisted=["other"])
    assert coverage.candidates(["docs"], names.is_changelog).issues == ()
    assert coverage.candidates([], names.is_readme).issues == ()


def test_location_keeps_readable_aliases_when_another_branch_is_unavailable(tmp_path: Path) -> None:
    """Simulated inventory of a case-sensitive tree with one unlisted CI alias."""
    blocked, visible = RelPath((".GITHUB",)), RelPath((".github",))
    workflows = visible.child("workflows")
    ci_file = workflows.child("build.yml")
    coverage = Coverage.of(
        Inventory(
            validate_root(str(tmp_path)),
            None,
            (
                Entry(blocked, EntryKind.DIRECTORY, blocked.name, identity=(1, 1)),
                Entry(visible, EntryKind.DIRECTORY, visible.name, identity=(1, 2)),
                Entry(workflows, EntryKind.DIRECTORY, workflows.name, identity=(1, 3)),
                Entry(ci_file, EntryKind.FILE, ci_file.name, size=1, identity=(1, 4), mtime_ns=1),
            ),
            (),
            (Skip(blocked, SkipReason.PERMISSION_DENIED),),
            (blocked,),
            ScanStatistics(),
        )
    )
    candidates = coverage.candidates((".github", "workflows"), lambda name: name.endswith(".yml"))
    assert [entry.path for entry in candidates.files] == [ci_file]
    assert candidates.issues == (Issue.PERMISSION_DENIED,)


# --- headings --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("# Install\n", ["Install"]),
        ("   ## Usage ##  \n", ["Usage"]),
        ("    # indented code\n", []),
        ("#Install\n", []),
        ("# #\n", ["#"]),
        ("####### seven\n", []),
        ("Install\n=======\n", ["Install"]),
        ("Usage\n---\n", ["Usage"]),
        ("Usage\n --- \n", []),
        ("\n---\n", []),
        ("= Getting Started\n", ["Getting Started"]),
        ("======= seven\n", []),
        ("*** Quick start\n", ["Quick start"]),
        ("<h2 class='x'>Examples</h2>\n", ["Examples"]),
        ("<H3>Setup</H3> and <h4>Usage</h4>\n", ["Setup", "Usage"]),
        ("```\n# Install\n```\n# Usage\n", ["Usage"]),
        ("```\n# Install\n```\t\n# Usage\n", ["Usage"]),
        ("~~~~\n# Install\n~~~\n# Still code\n~~~~\n", []),
        ("```\n# Install\n~~~\n", []),
        ("```\n# Install\n```` x\n# x\n", []),
        ("# Install\r\nUsage\r\n=====\r\n", ["Install", "Usage"]),
    ],
)
def test_heading_extraction(text: str, expected: list[str]) -> None:
    assert list(headings(text)) == expected


@pytest.mark.parametrize(
    ("heading", "install", "usage"),
    [
        ("Installation", True, False),
        ("Set up your environment", True, False),
        ("Setup.py internals", True, False),
        ("Reinstalling", False, False),
        ("Examples", False, True),
        ("Quickstart", False, True),
        ("How to use it", False, True),
        ("Usages", False, False),
    ],
)
def test_heading_keywords(heading: str, install: bool, usage: bool) -> None:
    text = f"# {heading}\n"
    assert has_heading(text, INSTALLATION_HEADING) is install
    assert has_heading(text, USAGE_HEADING) is usage


def test_heading_extraction_is_linear_on_hostile_lines() -> None:
    text = ("#" + " " * 200_000 + "x" + " " * 200_000 + "\n") * 3
    text += "<h1" + " " * 200_000 + "\n" + "<h1>" + "a" * 200_000 + "\n"
    started = time.perf_counter()
    found = list(headings(text))
    assert time.perf_counter() - started < 5.0
    assert found == ["x", "x", "x"]


def test_non_whitespace_count() -> None:
    assert non_whitespace_count(" a\tb\nc\u00a0d\u3000") == 4


# --- CI line heuristics ----------------------------------------------------------------------


def test_comment_lines_and_line_splitting() -> None:
    text = "a\r\n  # pytest\n// pytest\nrun: pytest # note\n\x0bpytest\n"
    assert text_lines(text) == ["a", "  # pytest", "// pytest", "run: pytest # note", "\x0bpytest"]
    assert [number for number, _ in non_comment_lines(text)] == [1, 4, 5]


@pytest.mark.parametrize(
    ("text", "tests", "coverage", "lint", "build"),
    [
        ("run: pytest --cov\n", True, True, False, False),
        ("# run: pytest --cov\n", False, False, False, False),
        ("run: echo 'pytest'\n", True, False, False, False),  # quotes are not interpreted
        ("run: pytest-cov-report\n", True, False, False, False),
        ("name: protest\n", False, False, False, False),  # \b prevents substring matches
        ("if: false\nrun: npm run lint\n", False, False, True, False),  # inactive steps count
        ("run: python3.12 -m build\n", False, False, False, True),
        ("uses: pypa/gh-action-pypi-publish@" + SHA + "\n", False, False, False, True),
        ("run: black --check .\n", False, False, True, False),
        ("run: black .\n", False, False, False, False),
    ],
)
def test_ci_line_facts(text: str, tests: bool, coverage: bool, lint: bool, build: bool) -> None:
    facts = ci_line_facts(text)
    assert (
        facts.runs_tests,
        facts.measures_coverage,
        facts.runs_static_analysis,
        facts.builds_or_releases,
    ) == (tests, coverage, lint, build)


@pytest.mark.parametrize(
    ("reference", "kind"),
    [
        ("./local/action", ReferenceKind.LOCAL),
        ("actions/checkout@" + SHA, ReferenceKind.PINNED),
        ("org/repo/path/sub@" + SHA, ReferenceKind.PINNED),
        ("actions/checkout@" + SHA.upper(), ReferenceKind.UNPINNED),
        ("actions/checkout@" + SHA[:39], ReferenceKind.UNPINNED),
        ("actions/checkout@v4", ReferenceKind.UNPINNED),
        ("actions/checkout@main", ReferenceKind.UNPINNED),
        ("actions/checkout", ReferenceKind.UNPINNED),
        ("${{ matrix.action }}@" + SHA, ReferenceKind.UNPINNED),
        ("docker://alpine@sha256:" + "a" * 64, ReferenceKind.DOCKER_DIGEST),
        ("docker://alpine:3.20", ReferenceKind.UNPINNED),
        ("docker://alpine@sha256:" + "A" * 64, ReferenceKind.UNPINNED),
    ],
)
def test_reference_classification(reference: str, kind: ReferenceKind) -> None:
    assert classify_reference(reference) is kind


def test_uses_lines_are_found_with_line_numbers() -> None:
    text = (
        "steps:\n"
        "  - uses: actions/checkout@v4\n"
        "  - name: x\n"
        f"    uses: 'actions/setup-python@{SHA}'\n"
        "    # uses: evil/action@main\n"
        '  - Uses: "other/action@v1" # comment\n'
        "  - run: echo uses: fake/thing@v1\n"
    )
    assert ci_line_facts(text).unpinned_reference_lines == (2, 6)


@pytest.mark.parametrize(
    ("line", "matches"),
    [
        ("curl -sSL https://example.invalid/x.sh | bash", True),
        ("wget -qO- https://example.invalid/x | sudo  sh", True),
        ("curl https://example.invalid/x |python3", True),
        ("iwr https://example.invalid/x | iex", True),
        ("iex (New-Object Net.WebClient).DownloadString('x')", True),
        ("curl -o install.sh https://example.invalid/x.sh", False),
        ("curl https://example.invalid/x | tee out | grep y", False),
        ("# curl https://example.invalid/x | bash", False),
        ("echo curl | bash", True),  # documented heuristic: no shell parsing
    ],
)
def test_pipe_to_shell(line: str, matches: bool) -> None:
    assert bool(ci_line_facts(line + "\n").pipe_to_shell_lines) is matches
