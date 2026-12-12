"""CI/CD predicates and trust boundaries checked through the library audit."""

from pathlib import Path

import pytest

from helpers.audit_helpers import (
    ABSENT,
    NO_VIOLATION,
    NOT_INSPECTABLE,
    PASS,
    PREREQ_FAILED,
    PREREQ_INCONCLUSIVE,
    VIOLATION,
    audit,
    located,
    reasons,
    result,
    verdict,
)
from helpers.repo_builder import Tree, build
from repoaudit.limits import ScanLimits

SHA = "0123456789abcdef0123456789abcdef01234567"
DIGEST = "ab" * 32
CI_RULES = ("CI-002", "CI-003", "CI-004", "CI-005")


def _with_file(path: str, text: str | bytes) -> Tree:
    tree: Tree = {}
    contents: Tree | str | bytes = text
    for name in reversed(path.split("/")):
        tree = {name: contents}
        contents = tree
    return tree


@pytest.mark.trace("T-RUL-CI-001")
@pytest.mark.parametrize(
    "path",
    [
        ".github/workflows/main.yml",
        ".github/workflows/main.yaml",
        ".gitea/workflows/main.yml",
        ".forgejo/workflows/main.yaml",
        ".gitlab-ci.yml",
        "azure-pipelines.yml",
        "azure-pipelines.yaml",
        ".azure-pipelines/main.yml",
        ".circleci/config.yml",
        ".circleci/config.yaml",
        ".travis.yml",
        "Jenkinsfile",
        "bitbucket-pipelines.yml",
        ".drone.yml",
        ".woodpecker.yml",
        ".woodpecker.yaml",
        ".woodpecker/main.yaml",
        ".buildkite/pipeline.yml",
        ".buildkite/pipeline.yaml",
        "appveyor.yml",
        ".appveyor.yml",
        ".cirrus.yml",
    ],
)
def test_ci_file_locations_require_a_regular_nonempty_file(tmp_path: Path, path: str) -> None:
    root = build(tmp_path / "repo", _with_file(path.swapcase(), b"\xff"))
    outcome = audit(root)
    assert verdict(outcome, "CI-001") == PASS
    assert result(outcome, "CI-001").evidence == (path.swapcase(),)


@pytest.mark.trace("T-RUL-CI-001", "T-RUL-CI-002", "T-RUL-CI-003", "T-RUL-CI-004", "T-RUL-CI-005")
def test_ci_presence_and_prerequisites_distinguish_listing_from_reading(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real size checks, with link, open and directory-listing faults simulated."""
    root = build(
        tmp_path / "repo",
        {
            ".gitlab-ci.yml": "",
            ".github": {"workflows": {"nested": {"ci.yml": "x"}}},
            "docs": {"Jenkinsfile": "not at root"},
            ".goreleaser.yml": "",
        },
    )
    absent = audit(root)
    assert verdict(absent, "CI-001") == ABSENT
    for rule in CI_RULES:
        assert verdict(absent, rule) == PREREQ_FAILED
        assert located(absent, rule) == [(f"{rule}.prerequisite", None, None)]
    for faults in ({"links": [".gitlab-ci.yml"]}, {"unlisted": [".github/workflows"]}):
        with monkeypatch.context() as patch:
            inconclusive = audit(root, patch, **faults)
        assert verdict(inconclusive, "CI-001") == NOT_INSPECTABLE
        for rule in CI_RULES:
            assert verdict(inconclusive, rule) == PREREQ_INCONCLUSIVE
            assert reasons(inconclusive, rule) == ("prerequisite_inconclusive",)
    (root / ".gitlab-ci.yml").write_bytes(b"script: pytest\n")
    unread = audit(root, monkeypatch, unread=[".gitlab-ci.yml"])
    assert verdict(unread, "CI-001") == PASS
    for rule in ("CI-002", "CI-003", "CI-004"):
        assert verdict(unread, rule) == NOT_INSPECTABLE
        assert reasons(unread, rule) == ("permission_denied",)
    assert verdict(unread, "CI-005") == PASS  # separate release configuration


@pytest.mark.trace("T-RUL-CI-001", "T-RUL-CI-002", "T-RUL-CI-003", "T-RUL-CI-004", "T-RUL-CI-005")
def test_root_gitlab_is_prioritized_retained_and_classified_without_github(tmp_path: Path) -> None:
    script = "script:\n  - pytest --cov\n  - ruff check .\n  - uv build\n"
    root = build(tmp_path / "repo", {"!data": "a" * 100, ".gitlab-ci.yml": script})
    for limits in (
        ScanLimits(),
        ScanLimits(max_file_bytes=100, binary_sniff_bytes=16, max_total_read_bytes=100),
    ):
        outcome = audit(root, limits=limits)
        for rule in ("CI-001", "CI-002", "CI-005", "TST-004", "TST-005"):
            assert verdict(outcome, rule) == PASS
            assert result(outcome, rule).evidence == (".gitlab-ci.yml",)
        for rule in ("CI-003", "CI-004"):
            assert verdict(outcome, rule) == NO_VIOLATION
    assert outcome.incomplete_reasons == ("read_budget_exhausted",)


@pytest.mark.trace("T-RUL-CI-002")
@pytest.mark.parametrize(
    "command",
    [
        "ruff check .",
        "flake8",
        "pylint",
        "mypy",
        "pyright",
        "black . --check",
        "isort . --check",
        "eslint .",
        "prettier . --check",
        "tsc --noEmit",
        "biome ci",
        "golangci-lint",
        "go vet ./...",
        "staticcheck",
        "cargo clippy",
        "cargo fmt",
        "rubocop",
        "shellcheck",
        "hadolint",
        "pre-commit",
        "actionlint",
        "npm lint",
        "pnpm run lint",
        "make lint",
        "ktlint",
        "detekt",
        "spotlessCheck",
        "checkstyle",
        "dotnet format",
        "clang-tidy",
        "cppcheck",
        "super-linter",
        "deno fmt",
        "swiftlint",
    ],
)
def test_static_analysis_line_patterns(tmp_path: Path, command: str) -> None:
    outcome = audit(build(tmp_path / "repo", {".gitlab-ci.yml": f"script: {command}\n"}))
    assert verdict(outcome, "CI-002") == PASS


@pytest.mark.trace("T-RUL-CI-002", "T-RUL-CI-003", "T-RUL-CI-004", "T-RUL-CI-005")
def test_unsupported_ci_and_unrelated_gaps(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Simulated listing denial outside CI scope, with real unsupported CI text."""
    root = build(
        tmp_path / "repo", {".gitlab-ci.yml": "# ruff\n// uv build\nrun: black .\n", "docs": {}}
    )
    with monkeypatch.context() as faults:
        outcome = audit(root, faults, unlisted=["docs"])
    assert verdict(outcome, "CI-002") == ABSENT
    assert verdict(outcome, "CI-003") == NO_VIOLATION
    assert verdict(outcome, "CI-004") == NO_VIOLATION
    assert verdict(outcome, "CI-005") == ABSENT
    (root / ".gitlab-ci.yml").write_bytes(b"\xffruff check .")
    outcome = audit(root)
    for rule in CI_RULES:
        assert verdict(outcome, rule) == NOT_INSPECTABLE
        assert reasons(outcome, rule) == ("unsupported_encoding",)
    assert outcome.scan_complete


@pytest.mark.trace("T-RUL-CI-003")
@pytest.mark.parametrize(
    ("reference", "expected"),
    [
        (f"actions/checkout@{SHA}", NO_VIOLATION),
        (f"owner/repo/sub/dir@{SHA}", NO_VIOLATION),
        (f"owner/repo/{'segment/' * 155}leaf@{SHA}", NO_VIOLATION),
        (f"actions/checkout@{SHA.upper()}", VIOLATION),
        (f"actions/checkout@{SHA[:-1]}", VIOLATION),
        (f"actions/checkout@{SHA}0", VIOLATION),
        ("actions/checkout@v4", VIOLATION),
        ("actions/checkout@main", VIOLATION),
        ("actions/checkout", VIOLATION),
        ("${{ matrix.action }}", VIOLATION),
        ("./local/action", NO_VIOLATION),
        (f"docker://alpine@sha256:{DIGEST}", NO_VIOLATION),
        (f"docker://alpine@sha256:{DIGEST[:-1]}", VIOLATION),
        (f"docker://alpine@sha256:{DIGEST}0", VIOLATION),
        (f"docker://alpine@sha256:{DIGEST.upper()}", VIOLATION),
        ("docker://alpine:3.20", VIOLATION),
    ],
)
def test_ci_pinning_requires_exact_boundaries(
    tmp_path: Path, reference: str, expected: tuple[str, str]
) -> None:
    # Deliberately exceed the inherited indentation cap while keeping the same predicate.
    line = " " * 500 + "-  USES: " + " " * 300 + f"'{reference}' # comment\n"
    data = "# uses: actions/other@v1\n" + line
    outcome = audit(build(tmp_path / "repo", {".gitlab-ci.yml": data}))
    assert verdict(outcome, "CI-003") == expected
    findings = [("CI-003.unpinned-action", ".gitlab-ci.yml", 2)] if expected == VIOLATION else []
    assert located(outcome, "CI-003") == findings


@pytest.mark.trace("T-RUL-CI-004")
@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("curl https://example.invalid/x | bash", VIOLATION),
        ("wget https://example.invalid/x | sudo dash", VIOLATION),
        ("curl https://example.invalid/x | python3.12", VIOLATION),
        ("iwr https://example.invalid/x | iex", VIOLATION),
        ("Invoke-RestMethod https://example.invalid/x | Invoke-Expression", VIOLATION),
        ("iex (New-Object Net.WebClient).DownloadString('file')", VIOLATION),
        ("iex (irm https://example.invalid/x)", VIOLATION),
        ("// wget https://example.invalid/x | sh", NO_VIOLATION),
        ("# curl https://example.invalid/x | bash", NO_VIOLATION),
        ("curl -o local.sh https://example.invalid/x", NO_VIOLATION),
        ("wget https://example.invalid/x | tee output", NO_VIOLATION),
        ("curl" + " " * 500 + "|sh", VIOLATION),
        ("curl" + " " * 501 + "|sh", NO_VIOLATION),
    ],
)
def test_ci_pipe_to_shell_patterns(tmp_path: Path, command: str, expected: tuple[str, str]) -> None:
    outcome = audit(build(tmp_path / "repo", {"Jenkinsfile": f"steps\n{command}\n"}))
    assert verdict(outcome, "CI-004") == expected
    findings = [("CI-004.pipe-to-shell", "Jenkinsfile", 2)] if expected == VIOLATION else []
    assert located(outcome, "CI-004") == findings


@pytest.mark.trace("T-RUL-CI-002", "T-RUL-CI-003", "T-RUL-CI-004", "T-RUL-CI-005")
def test_ci_positive_and_negative_decisions_with_unknown_candidates(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A known CI file supplies decisive evidence despite a simulated unlisted CI location."""
    root = build(
        tmp_path / "repo",
        {
            "Jenkinsfile": "ruff check .\nuv build\nuses: x/y@main\ncurl https://example.invalid/x|bash\n",
            ".github": {"workflows": {}},
        },
    )
    outcome = audit(root, monkeypatch, unlisted=[".github/workflows"])
    assert verdict(outcome, "CI-002") == PASS
    assert verdict(outcome, "CI-005") == PASS
    assert verdict(outcome, "CI-003") == VIOLATION
    assert verdict(outcome, "CI-004") == VIOLATION


@pytest.mark.trace("T-RUL-CI-005")
@pytest.mark.parametrize(
    "name",
    [
        ".goreleaser.yml",
        ".goreleaser.yaml",
        ".releaserc",
        ".releaserc.json",
        ".releaserc.yml",
        ".releaserc.yaml",
        "release.config.js",
        "release-please-config.json",
        ".release-it.json",
    ],
)
def test_release_configuration_alone_decides_after_ci_prerequisite(
    tmp_path: Path, name: str
) -> None:
    outcome = audit(build(tmp_path / "repo", {name: "", "Jenkinsfile": "safe"}))
    assert verdict(outcome, "CI-005") == PASS
    assert result(outcome, "CI-005").evidence == (name,)


@pytest.mark.trace("T-RUL-CI-005")
@pytest.mark.parametrize(
    "command",
    [
        "python3.12 -m build",
        "uv publish",
        "poetry build",
        "hatch publish",
        "flit build",
        "twine upload",
        "pypa/gh-action-pypi-publish",
        "pnpm publish",
        "cargo build --release",
        "cargo publish",
        "goreleaser",
        "docker build",
        "docker/build-push-action",
        "softprops/action-gh-release",
        "gh release",
        "actions/upload-artifact",
        "semantic-release",
        "release-please",
        "mvn -q package",
        "gradlew assemble",
        "dotnet pack",
        "cibuildwheel",
        "maturin publish",
    ],
)
def test_ci_build_or_release_signals(tmp_path: Path, command: str) -> None:
    outcome = audit(build(tmp_path / "repo", {"Jenkinsfile": command}))
    assert verdict(outcome, "CI-005") == PASS
