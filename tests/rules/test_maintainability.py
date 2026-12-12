"""Maintainability rule boundaries, configuration and coverage checks."""

from pathlib import Path

import pytest

from helpers.audit_helpers import (
    ABSENT,
    NO_SUBJECT,
    NO_VIOLATION,
    NOT_INSPECTABLE,
    PASS,
    VIOLATION,
    audit,
    located,
    reasons,
    result,
    verdict,
)
from helpers.repo_builder import Tree, build


@pytest.mark.trace("T-RUL-MNT-001")
@pytest.mark.parametrize(
    "name",
    [
        "ruff.toml",
        ".ruff.toml",
        ".flake8",
        ".pylintrc",
        "pylintrc",
        ".isort.cfg",
        ".eslintrc",
        ".eslintrc.cjs",
        "eslint.config.mjs",
        ".prettierrc",
        ".prettierrc.json",
        "prettier.config.mjs",
        "biome.json",
        "biome.jsonc",
        ".golangci.yml",
        ".golangci.yaml",
        ".golangci.toml",
        ".golangci.json",
        "rustfmt.toml",
        ".rustfmt.toml",
        "clippy.toml",
        ".clippy.toml",
        ".rubocop.yml",
        ".clang-format",
        ".clang-tidy",
        ".stylelintrc",
        ".stylelintrc.json",
        "stylelint.config.js",
        ".scalafmt.conf",
        ".swiftlint.yml",
        ".swiftformat",
        "detekt.yml",
        ".markdownlint.yaml",
        "deno.json",
        "deno.jsonc",
    ],
)
def test_linter_filename_evidence(tmp_path: Path, name: str) -> None:
    outcome = audit(build(tmp_path / "repo", {name.upper(): b"\xff"}))
    assert verdict(outcome, "MNT-001") == PASS


@pytest.mark.trace("T-RUL-MNT-001")
@pytest.mark.parametrize("tool", ["ruff", "black", "isort", "pylint", "flake8", "autopep8", "yapf"])
def test_linter_toml_tables(tmp_path: Path, tool: str) -> None:
    outcome = audit(build(tmp_path / "repo", {"pyproject.toml": f"[tool.{tool}]\n"}))
    assert verdict(outcome, "MNT-001") == PASS


@pytest.mark.trace("T-RUL-MNT-001")
@pytest.mark.parametrize(
    ("name", "section"),
    [
        (name, section)
        for name in ("setup.cfg", "tox.ini")
        for section in ("flake8", "pylint", "isort", "pycodestyle")
    ],
)
def test_linter_ini_sections(tmp_path: Path, name: str, section: str) -> None:
    outcome = audit(build(tmp_path / "repo", {name: f"[{section}]\n"}))
    assert verdict(outcome, "MNT-001") == PASS


@pytest.mark.trace("T-RUL-MNT-001")
@pytest.mark.parametrize(
    ("tree", "expected", "issues"),
    [
        ({"package.json": '{"eslintConfig":{}}'}, PASS, ()),
        ({"package.json": '{"prettier":null}'}, PASS, ()),
        ({"package.json": '{"devDependencies":{"eslintConfig":"1"}}'}, ABSENT, ()),
        ({"pyproject.toml": '["tool.ruff"]\n'}, ABSENT, ()),
        ({"pyproject.toml": '[tool]\nruff = "yes"\n'}, ABSENT, ()),
        ({"pyproject.toml": "[tool.ruff\n"}, NOT_INSPECTABLE, ("malformed_file",)),
        ({"pyproject.toml": b"\xff[tool.ruff]"}, NOT_INSPECTABLE, ("unsupported_encoding",)),
        ({"package.json": '{"eslintConfig":', ".flake8": ""}, PASS, ()),
        ({"docs": {"ruff.toml": ""}}, ABSENT, ()),
    ],
)
def test_linter_structured_evidence_and_failures(
    tmp_path: Path,
    tree: Tree,
    expected: tuple[str, str],
    issues: tuple[str, ...],
) -> None:
    outcome = audit(build(tmp_path / "repo", tree))
    assert verdict(outcome, "MNT-001") == expected
    assert reasons(outcome, "MNT-001") == issues


@pytest.mark.trace("T-RUL-MNT-001", "T-RUL-MNT-002", "T-RUL-MNT-004", "T-RUL-MNT-006")
def test_root_only_rules_ignore_gaps_elsewhere_but_relevant_names_matter(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Simulated links at matching names and an unrelated directory listing failure."""
    root = build(
        tmp_path / "repo",
        {".editorconfig": "", "docs": {}, "setup.cfg": "[metadata]", "requirements.txt": ""},
    )
    with monkeypatch.context() as faults:
        outside = audit(root, faults, unlisted=["docs"])
    for rule in ("MNT-001", "MNT-002", "MNT-004", "MNT-006"):
        assert verdict(outside, rule) == ABSENT
    for names, rules in (
        ([".editorconfig"], ("MNT-002",)),
        (["setup.cfg"], ("MNT-001", "MNT-006")),
        (["requirements.txt"], ("MNT-004",)),
    ):
        with monkeypatch.context() as faults:
            outcome = audit(root, faults, links=names)
        for rule in rules:
            assert verdict(outcome, rule) == NOT_INSPECTABLE
            assert reasons(outcome, rule) == ("link_not_followed",)


@pytest.mark.trace("T-RUL-MNT-002")
@pytest.mark.parametrize(("value", "expected"), [(b"", ABSENT), (b"\xff", PASS), (b"x", PASS)])
def test_editorconfig_needs_only_a_nonempty_file(
    tmp_path: Path,
    value: bytes,
    expected: tuple[str, str],
) -> None:
    outcome = audit(build(tmp_path / "repo", {".EDITORCONFIG": value}))
    assert verdict(outcome, "MNT-002") == expected


@pytest.mark.trace("T-RUL-MNT-003")
@pytest.mark.parametrize(
    "name",
    [
        ".pre-commit-config.yaml",
        ".pre-commit-config.yml",
        "lefthook.yml",
        "lefthook.yaml",
        ".lefthook.yml",
        ".lefthook.yaml",
    ],
)
def test_hook_framework_names_do_not_require_decoding(tmp_path: Path, name: str) -> None:
    assert verdict(audit(build(tmp_path / "repo", {name: b"\0"})), "MNT-003") == PASS


@pytest.mark.trace("T-RUL-MNT-003")
def test_husky_scope_and_subject(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Simulated listing and link gaps in the direct Husky scope."""
    root = build(tmp_path / "repo", {".husky": {"subdir": {"pre-commit": "x"}}, "src": {}})
    assert verdict(audit(root), "MNT-003") == ABSENT
    with monkeypatch.context() as faults:
        assert verdict(audit(root, faults, unlisted=[".husky/subdir"]), "MNT-003") == ABSENT
    with monkeypatch.context() as faults:
        missed = audit(root, faults, unlisted=[".husky"])
    assert verdict(missed, "MNT-003") == NOT_INSPECTABLE
    (root / ".husky" / "pre-commit").write_bytes(b"")
    assert verdict(audit(root), "MNT-003") == PASS
    outcome = audit(root, monkeypatch, links=[".husky/pre-commit"])
    assert verdict(outcome, "MNT-003") == NOT_INSPECTABLE
    assert reasons(outcome, "MNT-003") == ("link_not_followed",)


@pytest.mark.trace("T-RUL-MNT-004")
@pytest.mark.parametrize(
    "name",
    [
        "poetry.lock",
        "uv.lock",
        "Pipfile.lock",
        "pdm.lock",
        "pylock.toml",
        "pylock.build.toml",
        "package-lock.json",
        "npm-shrinkwrap.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "bun.lock",
        "bun.lockb",
        "deno.lock",
        "Cargo.lock",
        "go.sum",
        "Gemfile.lock",
        "composer.lock",
        "mix.lock",
        "Package.resolved",
        "pubspec.lock",
        "packages.lock.json",
        "gradle.lockfile",
        "conda-lock.yml",
        "flake.lock",
        "Manifest.toml",
    ],
)
def test_lockfile_needs_nonempty_content_by_size(tmp_path: Path, name: str) -> None:
    root = build(tmp_path / "repo", {name: ""})
    assert verdict(audit(root), "MNT-004") == ABSENT
    (root / name).write_bytes(b"\0")
    assert verdict(audit(root), "MNT-004") == PASS


@pytest.mark.trace("T-RUL-MNT-004")
@pytest.mark.parametrize(
    ("requirements", "expected", "issues"),
    [
        ("dep==1\nother===2\n", PASS, ()),
        ("  -r requirements-extra.txt\n # note\ndep==1\n", PASS, ()),
        ("", ABSENT, ()),
        (" # only a comment\n-r other.txt\n", ABSENT, ()),
        ("dep==1\nother >= 2\n", ABSENT, ()),
        ("dep ~= 1\n", ABSENT, ()),
        (b"\xffdep==1\n", NOT_INSPECTABLE, ("unsupported_encoding",)),
        (b"\0dep==1\n", NOT_INSPECTABLE, ("binary_content",)),
    ],
)
def test_requirements_pin_heuristic(
    tmp_path: Path,
    requirements: str | bytes,
    expected: tuple[str, str],
    issues: tuple[str, ...],
) -> None:
    outcome = audit(build(tmp_path / "repo", {"Requirements-Dev.txt": requirements}))
    assert verdict(outcome, "MNT-004") == expected
    assert reasons(outcome, "MNT-004") == issues


@pytest.mark.trace("T-RUL-MNT-004")
def test_requirements_read_gap_with_and_without_lockfile(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Simulated failed open of a requirements file."""
    root = build(tmp_path / "repo", {"requirements.txt": "dep==1\n"})
    with monkeypatch.context() as faults:
        outcome = audit(root, faults, unread=["requirements.txt"])
    assert verdict(outcome, "MNT-004") == NOT_INSPECTABLE
    assert reasons(outcome, "MNT-004") == ("permission_denied",)
    (root / "uv.lock").write_bytes(b"x")
    assert verdict(audit(root, monkeypatch, unread=["requirements.txt"]), "MNT-004") == PASS


@pytest.mark.trace("T-RUL-MNT-005")
@pytest.mark.parametrize(
    ("count", "expected"), [(999, NO_VIOLATION), (1000, NO_VIOLATION), (1001, VIOLATION)]
)
@pytest.mark.parametrize("line", [b"x\n", b"x\r\n", b"\xff\n"])
def test_source_line_limit_includes_test_files_and_unsupported_text(
    tmp_path: Path,
    count: int,
    expected: tuple[str, str],
    line: bytes,
) -> None:
    outcome = audit(build(tmp_path / "repo", {"tests": {"test_a.py": line * count}}))
    assert verdict(outcome, "MNT-005") == expected
    if expected == VIOLATION:
        assert located(outcome, "MNT-005") == [("MNT-005.long-file", "tests/test_a.py", None)]
        assert result(outcome, "MNT-005").findings[0].message == "File has 1001 lines."


@pytest.mark.trace("T-RUL-MNT-005")
def test_no_source_subject_and_relevant_source_gaps(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real binary and minified sources, plus simulated open/listing and link gaps."""
    root = build(tmp_path / "repo", {"bin.py": b"\0" * 4, "a.min.js": "x\n" * 1001, "dir": {}})
    assert verdict(audit(root), "MNT-005") == NO_SUBJECT
    (root / "short.py").write_bytes(b"x")
    for paths, expected, issues in (
        ({"unread": ["a.min.js"]}, NO_VIOLATION, ()),
        ({"links": ["short.py"]}, NO_SUBJECT, ()),
        ({"unread": ["short.py"]}, NOT_INSPECTABLE, ("permission_denied",)),
        ({"offline": ["short.py"]}, NOT_INSPECTABLE, ("offline_file",)),
        ({"unlisted": ["dir"]}, NOT_INSPECTABLE, ("permission_denied",)),
    ):
        with monkeypatch.context() as faults:
            outcome = audit(root, faults, **paths)
        assert verdict(outcome, "MNT-005") == expected
        assert reasons(outcome, "MNT-005") == issues
    (root / "long.py").write_bytes(b"x\n" * 1001)
    assert verdict(audit(root, monkeypatch, unread=["short.py"]), "MNT-005") == VIOLATION


@pytest.mark.trace("T-RUL-MNT-006")
@pytest.mark.parametrize(
    "name",
    [
        "mypy.ini",
        ".mypy.ini",
        "pyrightconfig.json",
        "tsconfig.json",
        ".flowconfig",
        "go.mod",
        "Cargo.toml",
        "pom.xml",
        "build.gradle",
        "build.gradle.kts",
        "Package.swift",
        "proj.csproj",
        "proj.fsproj",
        "proj.sln",
    ],
)
def test_type_checking_recognized_names(tmp_path: Path, name: str) -> None:
    outcome = audit(build(tmp_path / "repo", {name: ""}))
    assert verdict(outcome, "MNT-006") == PASS


@pytest.mark.trace("T-RUL-MNT-006")
@pytest.mark.parametrize(
    ("tree", "expected", "issues"),
    [
        ({"pyproject.toml": "[tool.mypy]\n"}, PASS, ()),
        ({"pyproject.toml": "[tool.pyright]\n"}, PASS, ()),
        ({"pyproject.toml": "[tool.basedpyright]\n"}, PASS, ()),
        ({"pyproject.toml": "[tool.ty]\n"}, PASS, ()),
        ({"setup.cfg": "[mypy]\n"}, PASS, ()),
        ({"pyproject.toml": '["tool.mypy"]\n'}, ABSENT, ()),
        ({"setup.cfg": "[Mypy]\n"}, ABSENT, ()),
        ({"tox.ini": "[mypy]\n", "src": {"tsconfig.json": ""}}, ABSENT, ()),
        ({"setup.cfg": "mypy]\n"}, NOT_INSPECTABLE, ("malformed_file",)),
        ({"pyproject.toml": b"\xff[tool.ty]"}, NOT_INSPECTABLE, ("unsupported_encoding",)),
        ({"pyproject.toml": "bad toml", "go.mod": ""}, PASS, ()),
    ],
)
def test_type_checking_structured_and_negative_cases(
    tmp_path: Path,
    tree: Tree,
    expected: tuple[str, str],
    issues: tuple[str, ...],
) -> None:
    outcome = audit(build(tmp_path / "repo", tree))
    assert verdict(outcome, "MNT-006") == expected
    assert reasons(outcome, "MNT-006") == issues
