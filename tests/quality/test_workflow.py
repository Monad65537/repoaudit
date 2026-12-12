"""Static checks of the CI workflow configuration (T-XPL-004).

No YAML parser is available to the standard library, so these checks read the workflow
as text. They guard the security and evidence properties that the release gates depend
on; they do not replace GitHub's own validation of the workflow, which happens only when
the workflow runs (T-XPL-001).
"""

import ast
import re

import pytest

from helpers.doc_tables import REPO_ROOT

pytestmark = pytest.mark.trace("T-XPL-004")

WORKFLOW = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
EVIDENCE = REPO_ROOT / ".github" / "scripts" / "ci_evidence.py"
POSIX_TESTS = REPO_ROOT / "tests" / "acceptance" / "test_posix_access.py"
LINES = WORKFLOW.splitlines()


def _run_blocks() -> list[str]:
    """The text of every ``run:`` value (inline or block scalar)."""
    blocks: list[str] = []
    for index, line in enumerate(LINES):
        match = re.match(r"^(\s*)(?:- )?run: ?(.*)$", line)
        if match is None:
            continue
        indent, value = len(match.group(1)), match.group(2)
        body = [] if value in ("|", ">-", ">") else [value]
        for following in LINES[index + 1 :]:
            if following.strip() and len(following) - len(following.lstrip()) <= indent:
                break
            body.append(following)
        blocks.append("\n".join(body))
    return blocks


def test_matrix_covers_three_systems_and_three_pythons() -> None:
    assert "fail-fast: false" in WORKFLOW
    assert "os: [ubuntu-26.04, windows-2025, macos-26]" in WORKFLOW
    assert 'python: ["3.12", "3.13", "3.14"]' in WORKFLOW
    assert re.search(r"(?m)^    timeout-minutes: \d+$", WORKFLOW)


def test_triggers() -> None:
    assert re.search(r"(?m)^on:\n  push:\n  pull_request:\n  workflow_dispatch:\n", WORKFLOW)
    assert "pull_request_target" not in WORKFLOW


def test_permissions_are_read_only() -> None:
    permissions = re.findall(r"(?m)^\s*permissions:\n\s+(\S.*)$", WORKFLOW)
    assert permissions == ["contents: read"] * 3  # workflow, build job, verify job
    assert ": write" not in WORKFLOW
    assert "secrets." not in WORKFLOW


def test_checkout_does_not_persist_credentials() -> None:
    assert re.search(
        r"uses: actions/checkout@[0-9a-f]{40} # v[\d.]+\n\s+with:\n\s+persist-credentials: false",
        WORKFLOW,
    )


def test_every_action_is_pinned_to_a_full_sha_with_its_release() -> None:
    uses = re.findall(r"(?m)^\s*(?:- )?uses: (\S+)(.*)$", WORKFLOW)
    assert uses
    for reference, comment in uses:
        assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", reference), reference
        assert re.fullmatch(r" # v\d+\.\d+\.\d+", comment), (reference, comment)


def test_run_scripts_use_no_expressions() -> None:
    blocks = _run_blocks()
    assert len(blocks) >= 10
    for block in blocks:
        assert "${{" not in block, block


def test_locked_installation_and_managed_interpreter() -> None:
    assert "uv sync --locked" in WORKFLOW
    assert "UV_PYTHON_PREFERENCE: only-managed" in WORKFLOW
    commands = [
        line.strip()
        for block in _run_blocks()
        for line in block.splitlines()
        if line.strip().startswith("uv run")
    ]
    assert commands
    assert all(command.startswith("uv run --locked ") for command in commands)


def test_mandatory_posix_step_enforces_every_real_posix_test() -> None:
    assert "if: ${{ !cancelled() && runner.os != 'Windows' }}" in WORKFLOW
    assert "tests/acceptance/test_posix_access.py" in WORKFLOW
    assert "--require-posix" in WORKFLOW


def test_junit_reports_are_fresh_and_the_posix_gate_always_runs() -> None:
    """Each report is deleted before its pytest run and checked against a time recorded
    before that run (T-XPL-005); the POSIX gate runs even when pytest fails."""
    blocks = [block for block in _run_blocks() if "--junitxml" in block]
    assert len(blocks) == 3  # full suite, POSIX gate, installed distributions
    for block in blocks:
        assert block.index("rm -f ") < block.index("date +%s") < block.index("pytest ")
    gates = [block for block in _run_blocks() if "ci_evidence.py junit" in block]
    assert len(gates) == 3
    assert all("--not-before" in block for block in gates)
    posix = next(block for block in gates if "--require-posix" in block)
    packaging = next(block for block in gates if "junit packaging" in block)
    for gate in (posix, packaging):
        assert "|| status=$?" in gate
        assert gate.rstrip().endswith('exit "${status}"')
    required = next(
        node.value
        for node in ast.walk(ast.parse(EVIDENCE.read_text(encoding="utf-8")))
        if isinstance(node, ast.Assign)
        and any(getattr(target, "id", None) == "REQUIRED_POSIX_TESTS" for target in node.targets)
    )
    names = {element.value for element in required.elts}
    defined = {
        node.name
        for node in ast.parse(POSIX_TESTS.read_text(encoding="utf-8")).body
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    }
    assert names == defined
    assert len(names) == 9


def test_artifacts_are_limited_to_the_distributions_and_the_evidence() -> None:
    paths = re.findall(r"(?m)^\s+path: (.+)$", WORKFLOW)
    assert paths == [
        "${{ runner.temp }}/dist/",  # upload: the sdist and the wheel only
        "${{ runner.temp }}/dist",  # download into the verify job
        "${{ runner.temp }}/repoaudit-evidence/",
    ]
    assert WORKFLOW.count("retention-days: 30") == 2
    assert "digest-mismatch: error" in WORKFLOW


def test_distributions_are_built_once_and_tested_on_every_configuration() -> None:
    """The build job builds the sdist and the wheel once with the hash-pinned backend;
    every matrix job depends on it and must run T-PKG-001 and T-PKG-002 on those files."""
    builds = [block for block in _run_blocks() if "uv build" in block]
    assert len(builds) == 1
    assert "--build-constraints .github/build-constraints.txt" in builds[0]
    assert "--require-hashes" in builds[0]
    assert "SOURCE_DATE_EPOCH" in builds[0]
    assert re.search(
        r"(?m)^  build:\n    name: Build distributions\n    runs-on: ubuntu-", WORKFLOW
    )
    assert re.search(r"(?m)^  verify:\n(?:    .*\n)*?    needs: build\n", WORKFLOW)
    assert WORKFLOW.count('REPOAUDIT_REQUIRE_DIST: "1"') == 2  # build job and every matrix job
    assert "distributions-sha256.txt" in WORKFLOW  # digests of the files each job tested
    constraints = (REPO_ROOT / ".github" / "build-constraints.txt").read_text(encoding="utf-8")
    requirements = [line for line in constraints.splitlines() if re.match(r"^[A-Za-z]", line)]
    assert len(requirements) == 1
    assert re.fullmatch(r"setuptools==\d+\.\d+\.\d+ \\", requirements[0])
    assert len(re.findall(r"--hash=sha256:[0-9a-f]{64}", constraints)) >= 1


def test_nothing_is_published_or_deployed() -> None:
    for forbidden in (
        "uv publish",
        "twine upload",
        "gh-action-pypi-publish",
        "id-token",
        "gh release",
        "action-gh-release",
        "secrets.",
        "environment:",
    ):
        assert forbidden not in WORKFLOW, forbidden
