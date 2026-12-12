"""Byte-for-byte determinism through the public CLI in one interpreter."""

from pathlib import Path

import pytest

from helpers.fixture_repositories import mixed_tree
from helpers.repo_builder import build
from repoaudit.cli import main


@pytest.mark.trace("T-DET-001")
@pytest.mark.parametrize("output_format", ["json", "text", "markdown"])
def test_repeated_public_reports_are_byte_identical(
    tmp_path: Path,
    capsysbinary: pytest.CaptureFixture[bytes],
    output_format: str,
) -> None:
    root = build(tmp_path / "repo", mixed_tree())
    args = ["scan", str(root), "--format", output_format, "--fail-under", "45"]
    assert main(args) == 0
    first = capsysbinary.readouterr()
    assert main(args) == 0
    second = capsysbinary.readouterr()
    assert first == second
    assert first.out.endswith(b"\n")
    assert first.err == b""
