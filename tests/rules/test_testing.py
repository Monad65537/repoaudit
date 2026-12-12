"""Testing rules, using real fixtures and path-specific simulated coverage gaps."""

from pathlib import Path

import pytest

from helpers.audit_helpers import (
    ABSENT,
    NOT_INSPECTABLE,
    NOT_MET,
    PASS,
    PREREQ_FAILED,
    PREREQ_INCONCLUSIVE,
    WITHIN,
    audit,
    located,
    reasons,
    result,
    verdict,
)
from helpers.repo_builder import Tree, build

TEST_NAMES = (
    "test_core.py",
    "core_test.py",
    "core_test.go",
    "CoreTest.java",
    "CoreTests.java",
    "CoreIT.java",
    "CoreTest.kt",
    "CoreTests.kt",
    "CoreTest.cs",
    "CoreTests.cs",
    "core_spec.rb",
    "core_test.rb",
    "test_core.rb",
    "CoreTest.php",
    "core_test.exs",
    "CoreTests.swift",
    "core_test.dart",
    *(
        f"core.{style}.{extension}"
        for style in ("test", "spec")
        for extension in ("js", "jsx", "mjs", "cjs", "ts", "tsx", "mts", "cts")
    ),
)


@pytest.mark.trace("T-RUL-TST-001")
@pytest.mark.parametrize("name", TEST_NAMES)
def test_named_test_files_count(tmp_path: Path, name: str) -> None:
    outcome = audit(build(tmp_path / "repo", {name.swapcase(): ""}))
    assert verdict(outcome, "TST-001") == PASS
    assert result(outcome, "TST-001").evidence == (name.swapcase(),)


@pytest.mark.trace("T-RUL-TST-001")
@pytest.mark.parametrize("name", ["test", "tests", "spec", "specs", "__tests__", "testing", "e2e"])
def test_source_files_in_test_directories_count(tmp_path: Path, name: str) -> None:
    tree = {
        "src": {name.upper(): {"deep": {"arbitrary.py": "", "conftest.py": "", "__init__.py": ""}}}
    }
    outcome = audit(build(tmp_path / "repo", tree))
    assert verdict(outcome, "TST-001") == PASS
    assert len(result(outcome, "TST-001").evidence) == 3


@pytest.mark.trace("T-RUL-TST-001", "T-RUL-TST-002")
def test_names_only_and_relevant_vs_irrelevant_gaps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Offline classification, a link, listing denial and read denial are simulated."""
    root = build(
        tmp_path / "repo",
        {
            "test_core.py": b"\xf0",
            "ordinary.py": "",
            "unsupported": "",
            "tests": {"test_bundle.min.js": "", "test_notes.txt": "", "test_fake.py": {}},
        },
    )
    with monkeypatch.context() as faults:
        safe = audit(root, faults, unread=["test_core.py"], offline=["unsupported"])
    assert verdict(safe, "TST-001") == PASS
    assert verdict(safe, "TST-002") == WITHIN
    with monkeypatch.context() as faults:
        hidden = audit(root, faults, links=["test_core.py"], offline=["unsupported"])
    assert verdict(hidden, "TST-001") == ABSENT
    assert verdict(hidden, "TST-002") == NOT_MET
    with monkeypatch.context() as faults:
        unavailable = audit(root, faults, offline=["test_core.py"])
    assert verdict(unavailable, "TST-001") == NOT_INSPECTABLE
    assert reasons(unavailable, "TST-001") == ("offline_file",)
    assert verdict(unavailable, "TST-002") == NOT_INSPECTABLE
    with monkeypatch.context() as faults:
        partial = audit(root, faults, unlisted=["tests"])
    assert verdict(partial, "TST-001") == PASS
    assert verdict(partial, "TST-002") == NOT_INSPECTABLE
    assert reasons(partial, "TST-002") == ("permission_denied",)


@pytest.mark.trace("T-RUL-TST-002")
@pytest.mark.parametrize(
    ("tests", "sources", "expected", "minimum"),
    [
        (0, 0, NOT_MET, 1),
        (0, 1, NOT_MET, 1),
        (1, 0, WITHIN, 1),
        (1, 9, WITHIN, 1),
        (1, 10, WITHIN, 1),
        (1, 11, NOT_MET, 2),
        (2, 20, WITHIN, 2),
        (2, 21, NOT_MET, 3),
    ],
)
def test_ratio_uses_integers_and_at_least_one_test(
    tmp_path: Path,
    tests: int,
    sources: int,
    expected: tuple[str, str],
    minimum: int,
) -> None:
    tree = {
        "src": {f"m{i}.py": "" for i in range(sources)},
        "tests": {f"test_m{i}.py": "" for i in range(tests)},
    }
    outcome = audit(build(tmp_path / "repo", tree))
    assert verdict(outcome, "TST-002") == expected
    row = result(outcome, "TST-002")
    assert f"at least {minimum} required" in row.summary
    if expected == NOT_MET:
        assert [(f.code, f.message) for f in row.findings] == [
            (
                "TST-002.low-ratio",
                f"T={tests}, S={sources}; at least {minimum} test file(s) required.",
            ),
        ]


@pytest.mark.trace("T-RUL-TST-003")
@pytest.mark.parametrize(
    "name",
    [
        "pytest.ini",
        "tox.ini",
        "noxfile.py",
        "conftest.py",
        "jest.config.cjs",
        "vitest.config.ts",
        "vitest.workspace.js",
        "karma.conf.js",
        ".mocharc",
        ".mocharc.json",
        "ava.config.cjs",
        "playwright.config.ts",
        "cypress.config.ts",
        "phpunit.xml",
        "phpunit.xml.dist",
        ".rspec",
        "CTestTestfile.cmake",
        "go.mod",
        "Cargo.toml",
        "mix.exs",
        "pom.xml",
        "build.gradle",
        "build.gradle.kts",
        "Package.swift",
        "deno.json",
        "deno.jsonc",
    ],
)
def test_runner_presence_only_candidates(tmp_path: Path, name: str) -> None:
    # These predicates depend on the name even when byte content is undecodable or malformed.
    outcome = audit(build(tmp_path / "repo", {name: b"\xff[invalid"}))
    assert verdict(outcome, "TST-003") == PASS


@pytest.mark.trace("T-RUL-TST-003")
@pytest.mark.parametrize(
    ("tree", "expected", "issues"),
    [
        ({"tests": {"conftest.py": ""}}, PASS, ()),
        ({"src": {"conftest.py": ""}, ".coveragerc": ""}, ABSENT, ()),
        ({"tests": {"pytest.ini": ""}}, ABSENT, ()),
        ({"pyproject.toml": "[tool.pytest.ini_options]\n"}, PASS, ()),
        ({"pyproject.toml": "[tool.pytest]\n"}, PASS, ()),
        ({"pyproject.toml": '["tool.pytest"]\n'}, ABSENT, ()),
        ({"pyproject.toml": "[[tool.pytest]]\n"}, ABSENT, ()),
        ({"setup.cfg": "[tool:pytest]\n"}, PASS, ()),
        ({"setup.cfg": "[pytest]\n"}, ABSENT, ()),
        ({"package.json": '{"scripts":{"test":"vitest"}}'}, PASS, ()),
        ({"package.json": '{"scripts":{"test":"echo no test specified"}}'}, ABSENT, ()),
        ({"package.json": '{"scripts":{"test":false}}'}, ABSENT, ()),
        ({"package.json": '{"scripts":{"test":"vitest"}'}, NOT_INSPECTABLE, ("malformed_file",)),
        ({"pyproject.toml": b"\xff[tool.pytest]"}, NOT_INSPECTABLE, ("unsupported_encoding",)),
        ({"setup.cfg": "malformed", "pytest.ini": ""}, PASS, ()),
    ],
)
def test_runner_structured_and_scoped_evidence(
    tmp_path: Path,
    tree: Tree,
    expected: tuple[str, str],
    issues: tuple[str, ...],
) -> None:
    outcome = audit(build(tmp_path / "repo", tree))
    assert verdict(outcome, "TST-003") == expected
    assert reasons(outcome, "TST-003") == issues


@pytest.mark.trace("T-RUL-TST-003")
def test_runner_has_scoped_gaps(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Simulated listing denial and simulated link or file read denial."""
    root = build(tmp_path / "repo", {"tests": {}, "src": {}, "setup.cfg": "[metadata]"})
    for faults, expected, issues in [
        ({"unlisted": ["src"]}, ABSENT, ()),
        ({"unlisted": ["tests"]}, NOT_INSPECTABLE, ("permission_denied",)),
        ({"links": ["setup.cfg"]}, NOT_INSPECTABLE, ("link_not_followed",)),
        ({"unread": ["setup.cfg"]}, NOT_INSPECTABLE, ("permission_denied",)),
    ]:
        with monkeypatch.context() as patch:
            outcome = audit(root, patch, **faults)
        assert verdict(outcome, "TST-003") == expected
        assert reasons(outcome, "TST-003") == issues


@pytest.mark.trace("T-RUL-TST-004")
@pytest.mark.parametrize(
    "command",
    [
        "PYTEST",
        "python3.12 -m unittest",
        "tox",
        "nox",
        "npm test",
        "pnpm run test",
        "yarn test",
        "bun test",
        "go test ./...",
        "cargo test",
        "cargo nextest",
        "./mvnw -q verify",
        "mvn test",
        "./gradlew clean check",
        "gradle test",
        "dotnet test",
        "make check",
        "make test",
        "rspec",
        "phpunit",
        "ctest",
        "mix test",
        "deno test",
        "swift test",
        "hatch run test",
        "jest",
        "vitest",
    ],
)
def test_ci_test_command_signals(tmp_path: Path, command: str) -> None:
    outcome = audit(build(tmp_path / "repo", {"Jenkinsfile": f"sh {command}\n"}))
    assert verdict(outcome, "TST-004") == PASS


@pytest.mark.trace("T-RUL-TST-004")
def test_ci_test_comments_and_prerequisites(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Candidate link and failed open are simulated."""
    root = build(tmp_path / "repo", {"Jenkinsfile": " # pytest\n// go test\nrun: protest\n"})
    assert verdict(audit(root), "TST-004") == ABSENT
    for faults, expected, issue in [
        ({"links": ["Jenkinsfile"]}, PREREQ_INCONCLUSIVE, "prerequisite_inconclusive"),
        ({"unread": ["Jenkinsfile"]}, NOT_INSPECTABLE, "permission_denied"),
    ]:
        with monkeypatch.context() as patch:
            outcome = audit(root, patch, **faults)
        assert verdict(outcome, "TST-004") == expected
        assert reasons(outcome, "TST-004") == (issue,)
    assert verdict(audit(build(tmp_path / "missing", {})), "TST-004") == PREREQ_FAILED
    binary = audit(build(tmp_path / "binary", {"Jenkinsfile": b"\0pytest"}))
    assert verdict(binary, "TST-004") == NOT_INSPECTABLE
    assert reasons(binary, "TST-004") == ("binary_content",)


@pytest.mark.trace("T-RUL-TST-005")
@pytest.mark.parametrize(
    "name",
    [
        ".coveragerc",
        "codecov.yml",
        ".codecov.yml",
        ".nycrc",
        ".nycrc.json",
        ".nycrc.yml",
        ".nycrc.yaml",
        ".c8rc",
        ".c8rc.json",
        "tarpaulin.toml",
        ".tarpaulin.toml",
    ],
)
def test_coverage_standalone_config_presence(tmp_path: Path, name: str) -> None:
    assert verdict(audit(build(tmp_path / "repo", {name: ""})), "TST-005") == PASS


@pytest.mark.trace("T-RUL-TST-005")
@pytest.mark.parametrize(
    ("tree", "expected", "issues"),
    [
        ({".github": {".codecov.yml": ""}}, PASS, ()),
        ({"docs": {".codecov.yml": ""}}, ABSENT, ()),
        ({"pytest.ini": "[pytest]\naddopts = --cov\n"}, ABSENT, ()),
        ({"pyproject.toml": "[tool.coverage.run]\n"}, PASS, ()),
        ({"setup.cfg": "[coverage:report]\n"}, PASS, ()),
        ({"tox.ini": "[coverage:run]\n"}, PASS, ()),
        ({"package.json": '{"nyc":{}}'}, PASS, ()),
        ({"package.json": '{"c8":null}'}, PASS, ()),
        ({"package.json": '{"jest":{"collectCoverage":false}}'}, PASS, ()),
        ({"package.json": '{"jest":{"coverageThreshold":{}}}'}, PASS, ()),
        ({"package.json": '{"scripts":{"test":"c8 vitest"}}'}, PASS, ()),
        ({"pyproject.toml": 'addopts = "--cov"\n'}, PASS, ()),
        ({"vitest.config.ts": "// --coverage\n# codecov\n"}, ABSENT, ()),
        ({"vitest.config.ts": "collectCoverage: true"}, PASS, ()),
        ({"jest.config.js": "reporter = 'coveralls'"}, PASS, ()),
        ({".gitlab-ci.yml": "script: go test ./... -cover\n"}, PASS, ()),
        ({"pyproject.toml": '[broken\nopts = "--cov"\n'}, NOT_INSPECTABLE, ("malformed_file",)),
        ({"package.json": '{"script":"--coverage",'}, NOT_INSPECTABLE, ("malformed_file",)),
        ({"package.json": '{"script":"--coverage",', ".coveragerc": ""}, PASS, ()),
        ({"jest.config.js": b"\xff--coverage"}, NOT_INSPECTABLE, ("unsupported_encoding",)),
        ({".gitlab-ci.yml": b"\xff--coverage"}, NOT_INSPECTABLE, ("unsupported_encoding",)),
    ],
)
def test_coverage_needs_relevant_evidence(
    tmp_path: Path,
    tree: Tree,
    expected: tuple[str, str],
    issues: tuple[str, ...],
) -> None:
    outcome = audit(build(tmp_path / "repo", tree))
    assert verdict(outcome, "TST-005") == expected
    assert reasons(outcome, "TST-005") == issues


@pytest.mark.trace("T-RUL-TST-005")
def test_coverage_location_gaps(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Simulated listing denial in a relevant and an irrelevant subtree."""
    root = build(tmp_path / "repo", {".github": {"workflows": {}}, "docs": {}})
    with monkeypatch.context() as faults:
        assert verdict(audit(root, faults, unlisted=["docs"]), "TST-005") == ABSENT
    outcome = audit(root, monkeypatch, unlisted=[".github/workflows"])
    assert verdict(outcome, "TST-005") == NOT_INSPECTABLE
    assert located(outcome, "TST-005") == []
