"""Threshold, incomplete-scan and operational-error exit codes through the public CLI."""

import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

from helpers.audit_helpers import prepare_audit
from helpers.fixture_repositories import complete_tree
from helpers.repo_builder import build
from helpers.secrets_factory import aws_access_key_id
from repoaudit import cli


@pytest.mark.trace("T-CLI-010", "T-CLI-013")
@pytest.mark.parametrize(
    ("threshold", "code", "shown"),
    [
        ("0", 0, "0"),
        ("21.999999", 0, "21.999999"),
        ("22", 0, "22"),
        ("22.000001", 1, "22.000001"),
        ("22.5", 1, "22.5"),
        ("100", 1, "100"),
        ("0.000001", 0, "0.000001"),
    ],
)
def test_minimal_fixture_threshold_and_report_delivery(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    threshold: str,
    code: int,
    shown: str,
) -> None:
    root = build(tmp_path / "repo", {"README.md": "# Demo\n"})
    result = cli.main(["scan", str(root), "--format", "json", "--fail-under", threshold])
    captured = capsys.readouterr()
    assert result == code
    summary = json.loads(captured.out)["summary"]
    assert summary["score"] == 22
    assert summary["threshold"] == float(threshold)
    assert summary["threshold_met"] is (code == 0)
    assert captured.err == (f"repoaudit: score 22 is below threshold {shown}\n" if code else "")


@pytest.mark.trace("T-CLI-010")
def test_perfect_fixture_meets_one_hundred(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = build(tmp_path / "repo", complete_tree())
    assert cli.main(["scan", str(root), "--fail-under", "100.000000"]) == 0
    captured = capsys.readouterr()
    assert "Score: 100/100" in captured.out
    assert "Threshold: 100 (met)" in captured.out
    assert captured.err == ""


@pytest.mark.trace("T-CLI-011")
@pytest.mark.parametrize(("threshold", "code"), [(None, 0), ("90", 0), ("90.5", 1), ("100", 1)])
def test_incomplete_audit_applies_threshold_to_lower_bound(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    threshold: str | None,
    code: int,
) -> None:
    """Simulate denied access to one file in the complete fixture."""
    root = build(tmp_path / "repo", complete_tree(incomplete=True))
    prepare_audit(root, monkeypatch, unread=["src/demo/extra.py"])
    args = ["scan", str(root), "--format", "json"]
    if threshold is not None:
        args += ["--fail-under", threshold]
    assert cli.main(args) == code
    captured = capsys.readouterr()
    report = json.loads(captured.out)
    assert (report["summary"]["score"], report["summary"]["score_upper_bound"]) == (90, 100)
    assert report["summary"]["threshold_met"] is (None if threshold is None else code == 0)
    assert report["scan"]["complete"] is False
    assert report["scan"]["incomplete_reasons"] == ["permission_denied"]
    warning = "repoaudit: warning: scan incomplete (permission_denied); score is a lower bound\n"
    assert captured.err == warning + (
        f"repoaudit: score 90 is below threshold {threshold}\n" if code else ""
    )


@pytest.mark.trace("T-CLI-012", "T-SEC-003")
@pytest.mark.parametrize(
    ("exception", "code"), [(RuntimeError, "internal_error"), (KeyboardInterrupt, "interrupted")]
)
def test_operational_failure_creates_no_report_and_keeps_input_private(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    exception: type[BaseException],
    code: str,
) -> None:
    """Simulate an abort inside audit after a real output path is validated."""
    root = build(tmp_path / "repo", {})
    target = tmp_path / "report.json"
    sensitive = aws_access_key_id()

    def abort(_: object) -> None:
        raise exception(sensitive)

    monkeypatch.setattr(cli, "run_audit", abort)
    assert cli.main(["scan", str(root), "--output", str(target)]) == 2
    using_file = capsys.readouterr()
    assert using_file.out == ""
    assert using_file.err.startswith(f"repoaudit: error: {code}: ")
    assert sensitive not in using_file.err
    assert "Traceback" not in using_file.err
    assert set(tmp_path.iterdir()) == {root}


@pytest.mark.trace("T-CLI-012")
def test_closed_pipe_is_an_operational_failure(tmp_path: Path) -> None:
    """A real child writes to a pipe whose reading end the test has closed."""
    root = build(tmp_path / "repo", {})
    with subprocess.Popen(  # noqa: S603 - invokes this package's entry point
        [sys.executable, "-m", "repoaudit", "scan", str(root), "--format", "json"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as process:
        assert process.stdout is not None
        assert process.stderr is not None
        process.stdout.close()
        try:
            code = process.wait(timeout=30)
        except subprocess.TimeoutExpired:
            process.kill()
            raise
        stderr = process.stderr.read()
    assert code == 2
    assert stderr.startswith(b"repoaudit: error: output_write_failed: ")
    assert b"Traceback" not in stderr
    assert b"Exception ignored" not in stderr


@pytest.mark.trace("T-CLI-012")
def test_stdout_encoding_error_is_reported_without_payload(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Simulate a text-only redirect unable to encode the rendered report."""

    class BadStream(io.StringIO):
        def write(self, text: str) -> int:
            raise UnicodeEncodeError("ascii", text, 0, 1, "synthetic failure")

    root = build(tmp_path / "repo", {})
    with monkeypatch.context() as patch, BadStream() as stream:
        patch.setattr(sys, "stdout", stream)
        code = cli.main(["scan", str(root), "--fail-under", "100"])
        assert stream.getvalue() == ""
    assert code == 2
    assert (
        capsys.readouterr().err
        == "repoaudit: error: output_write_failed: could not encode the report\n"
    )
