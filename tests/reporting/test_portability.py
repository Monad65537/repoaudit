"""Report byte encoding and exclusion of absolute host-specific paths."""

import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from helpers.repo_builder import build
from repoaudit.cli import main


@pytest.mark.trace("T-RPT-005", "T-RPT-009")
@pytest.mark.parametrize("format_name", ["text", "json", "markdown"])
@pytest.mark.parametrize("encoding", ["cp1250", "cp852"])
def test_redirected_cli_is_utf8_with_lf_under_polish_code_page(
    tmp_path: Path,
    format_name: str,
    encoding: str,
) -> None:
    # Japanese characters distinguish UTF-8 from the forced cp1250 console encoding.
    name = "Zażółć-日本語"
    root = build(tmp_path / "Machine-Specific-Parent" / name, {"README.md": "# Demo\n"})
    result = subprocess.run(  # noqa: S603 - invokes RepoAudit's module entry point
        [sys.executable, "-m", "repoaudit", "scan", str(root), "--format", format_name],
        env=dict(os.environ, PYTHONIOENCODING=f"{encoding}:strict"),
        capture_output=True,
        check=False,
        timeout=30,
    )
    assert (result.returncode, result.stderr) == (0, b"")
    assert b"\r" not in result.stdout
    assert not result.stdout.startswith(b"\xef\xbb\xbf")
    assert result.stdout.endswith(b"\n")
    assert not result.stdout.endswith(b"\n\n")
    text = result.stdout.decode("utf-8")
    assert "日本語" in text
    assert "Machine-Specific-Parent" not in text
    assert str(tmp_path) not in text
    assert tmp_path.as_posix() not in text
    if format_name == "json":
        assert json.loads(text)["target"] == {"name": name, "vcs": None}


@pytest.mark.trace("T-RPT-009")
def test_cp1250_text_wrapper_and_crlf_translation_are_bypassed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = build(tmp_path / "日本語", {})
    output = io.BytesIO()
    with (
        monkeypatch.context() as patch,
        io.TextIOWrapper(output, encoding="cp1250", newline="\r\n") as stdout,
    ):
        patch.setattr(sys, "stdout", stdout)
        code = main(["scan", str(root), "--format", "json"])
        data = output.getvalue()
    assert code == 0
    assert b"\r" not in data
    assert json.loads(data)["target"]["name"] == "日本語"
