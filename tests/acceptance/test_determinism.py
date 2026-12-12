"""Byte-for-byte determinism through the public CLI, in one interpreter (T-DET-001, T-DET-003)
and across fresh interpreters (T-DET-002, T-DET-004)."""

import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest

from helpers.fixture_repositories import mixed_tree
from helpers.repo_builder import Tree, build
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


# --- Subprocess runs ---------------------------------------------------------------------

FORMATS = ("json", "text", "markdown")


def _cli_bytes(root: Path, output_format: str, **environment: str) -> bytes:
    """Run the module entry point in a fresh interpreter and return its stdout."""
    result = subprocess.run(  # noqa: S603 - invokes RepoAudit's module entry point
        [sys.executable, "-m", "repoaudit", "scan", str(root), "--format", output_format],
        env={**os.environ, **environment},
        capture_output=True,
        check=False,
        timeout=60,
    )
    assert (result.returncode, result.stderr) == (0, b""), result.stderr
    return result.stdout


@pytest.mark.trace("T-DET-002")
def test_hash_seed_does_not_change_the_output(tmp_path: Path) -> None:
    """Real: fresh interpreters with different ``PYTHONHASHSEED`` values (set and string
    hashing, dict construction order) produce identical bytes in every format."""
    root = build(tmp_path / "repo", mixed_tree())
    for output_format in FORMATS:
        outputs = {
            _cli_bytes(root, output_format, PYTHONHASHSEED=seed)
            for seed in ("0", "1", "4242", "random")
        }
        assert len(outputs) == 1, output_format


def _reversed(tree: Tree) -> Tree:
    """The same tree with every directory's entries created in the opposite order."""
    return {
        name: _reversed(value) if isinstance(value, Mapping) else value
        for name, value in reversed(list(tree.items()))
    }


@pytest.mark.trace("T-DET-003")
def test_creation_order_times_and_parent_do_not_change_the_output(
    tmp_path: Path, capsysbinary: pytest.CaptureFixture[bytes]
) -> None:
    """Real: the same content created in opposite order, with different modification and
    access times, below a different parent directory, produces identical bytes."""
    first = build(tmp_path / "one" / "repo", mixed_tree())
    second = build(tmp_path / "two" / "nested parent" / "repo", _reversed(mixed_tree()))
    for index, path in enumerate(sorted(second.rglob("*"), reverse=True)):
        os.utime(path, (1_000_000_000 + index * 7_919, 1_500_000_000 - index * 104_729))
    for output_format in FORMATS:
        reports = []
        for root in (first, second):
            assert main(["scan", str(root), "--format", output_format]) == 0
            captured = capsysbinary.readouterr()
            assert captured.err == b""
            reports.append(captured.out)
        assert reports[0] == reports[1], output_format
        assert b"nested parent" not in reports[1]


ENVIRONMENTS = [
    pytest.param({"LC_ALL": "C", "LANG": "C"}, id="c-locale"),
    pytest.param({"LC_ALL": "C.UTF-8", "LANG": "C.UTF-8"}, id="c-utf8-locale"),
    pytest.param({"LC_ALL": "tr_TR.UTF-8", "LANG": "tr_TR.UTF-8"}, id="turkish-locale"),
    pytest.param({"LC_ALL": "pl_PL.ISO-8859-2", "LANGUAGE": "pl"}, id="polish-latin2-locale"),
    pytest.param({"PYTHONUTF8": "0", "PYTHONIOENCODING": "latin-1"}, id="latin1-stdout"),
    pytest.param({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-16"}, id="utf16-stdout"),
    pytest.param({"PYTHONIOENCODING": "ascii:strict", "TZ": "Asia/Kolkata"}, id="ascii-stdout"),
]


@pytest.mark.trace("T-DET-004")
@pytest.mark.parametrize("environment", ENVIRONMENTS)
def test_locale_and_console_encoding_do_not_change_the_output(
    tmp_path: Path, environment: dict[str, str]
) -> None:
    """Real: locale, language, time-zone and console-encoding variables in a fresh
    interpreter leave the report bytes unchanged (UTF-8, LF, no BOM). A locale that is not
    installed is ignored by the interpreter, so the test still runs everywhere."""
    root = build(tmp_path / "Zażółć-日本語", mixed_tree())
    neutral = {"LC_ALL": "", "LANG": "", "LANGUAGE": "", "PYTHONIOENCODING": "", "TZ": "UTC"}
    for output_format in FORMATS:
        expected = _cli_bytes(root, output_format, **neutral)
        assert _cli_bytes(root, output_format, **environment) == expected, output_format
        assert "日本語".encode() in expected
        assert b"\r" not in expected
        assert not expected.startswith(b"\xef\xbb\xbf")
