"""Command-line parsing and public scan dispatch."""

import errno
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import repoaudit.cli
from repoaudit.cli import main

ERROR_PREFIX = "repoaudit: error: "


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def snapshot(directory: Path) -> list[tuple[str, int]]:
    return sorted(
        (str(path.relative_to(directory)), path.stat().st_size) for path in directory.rglob("*")
    )


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    (root / "README.md").write_text("# Example\n", encoding="utf-8")
    return root


# --- Version and help (T-CLI-001, T-CLI-002) ------------------------------------------------


@pytest.mark.trace("T-CLI-001")
def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = run(capsys, "--version")
    assert code == 0
    assert out == "repoaudit 0.1.0\n"
    assert err == ""


@pytest.mark.trace("T-CLI-001")
def test_module_entry_point_reports_the_version() -> None:
    completed = subprocess.run(
        [sys.executable, "-m", "repoaudit", "--version"],
        capture_output=True,
        check=False,
        timeout=60,
    )
    assert completed.returncode == 0
    assert completed.stdout.strip() == b"repoaudit 0.1.0"
    assert completed.stderr == b""


@pytest.mark.trace("T-CLI-002")
def test_help(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = run(capsys, "--help")
    assert code == 0
    assert out.startswith("usage: repoaudit")
    assert "scan" in out
    assert "--version" in out
    assert "repository hygiene" in out
    assert "\x1b" not in out
    assert err == ""


@pytest.mark.trace("T-CLI-002")
def test_scan_help(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = run(capsys, "scan", "--help")
    assert code == 0
    assert out.startswith("usage: repoaudit scan")
    for option in ("PATH", "--format", "{text,json,markdown}", "--output", "--fail-under"):
        assert option in out
    assert "\x1b" not in out
    assert err == ""


# --- Argument errors (T-CLI-008) ------------------------------------------------------------


@pytest.mark.trace("T-CLI-008")
@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["scan"],
        ["audit", "."],
        ["--unknown"],
        ["scan", ".", "--unknown"],
        ["scan", ".", "--format", "html"],
        ["scan", ".", "--format", "JSON"],
        ["scan", ".", "--format"],
        ["scan", ".", "--form", "json"],  # abbreviations are disabled
        ["scan", ".", "--fail"],
        ["scan", ".", "--output"],
        ["scan", ".", "extra"],
    ],
)
def test_argument_errors(capsys: pytest.CaptureFixture[str], argv: list[str]) -> None:
    code, out, err = run(capsys, *argv)
    assert code == 2
    assert out == ""
    lines = err.splitlines()
    assert lines[0].startswith("usage: repoaudit")
    assert lines[-1].startswith(f"{ERROR_PREFIX}invalid_argument: ")
    assert "Traceback" not in err


# --- Thresholds (T-CLI-009) -----------------------------------------------------------------


@pytest.mark.trace("T-CLI-009")
@pytest.mark.parametrize(
    "value", ["nan", "inf", "-inf", "-1", "100.1", "1e2", "+50", "abc", "", " 50", "1_0"]
)
def test_invalid_thresholds_are_rejected(
    capsys: pytest.CaptureFixture[str], project: Path, value: str
) -> None:
    code, out, err = run(capsys, "scan", str(project), f"--fail-under={value}")
    assert code == 2
    assert out == ""
    assert err.startswith(f"{ERROR_PREFIX}invalid_threshold: ")
    assert err.count("\n") == 1


@pytest.mark.trace("T-CLI-009")
def test_negative_threshold_as_separate_argument(
    capsys: pytest.CaptureFixture[str], project: Path
) -> None:
    code, _, err = run(capsys, "scan", str(project), "--fail-under", "-1")
    assert code == 2
    assert err.startswith(f"{ERROR_PREFIX}invalid_threshold: ")


@pytest.mark.trace("T-CLI-009")
@pytest.mark.parametrize("value", ["0", "72.5", "100", "100.000000"])
def test_valid_thresholds_pass_validation(
    capsys: pytest.CaptureFixture[str], project: Path, value: str
) -> None:
    code, out, err = run(capsys, "scan", str(project), "--fail-under", value)
    assert code == (0 if value == "0" else 1)
    assert out.startswith("RepoAudit 0.1.0")
    assert "Threshold:" in out
    assert "invalid_threshold" not in err


# --- Target path errors (T-CLI-007) ---------------------------------------------------------


@pytest.mark.trace("T-CLI-007")
def test_missing_path(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    code, out, err = run(capsys, "scan", str(tmp_path / "missing"))
    assert (code, out) == (2, "")
    assert err.startswith(f"{ERROR_PREFIX}path_not_found: ")


@pytest.mark.trace("T-CLI-007")
def test_path_is_a_file(capsys: pytest.CaptureFixture[str], project: Path) -> None:
    code, out, err = run(capsys, "scan", str(project / "README.md"))
    assert (code, out) == (2, "")
    assert err.startswith(f"{ERROR_PREFIX}path_not_directory: ")


@pytest.mark.trace("T-CLI-007")
def test_unlistable_path(
    capsys: pytest.CaptureFixture[str], project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    resolved = os.path.realpath(project)
    real_scandir = os.scandir

    def denying_scandir(path: object = ".") -> object:
        if os.fspath(path) == resolved:  # type: ignore[arg-type]
            raise PermissionError(errno.EACCES, "denied")
        return real_scandir(path)  # type: ignore[arg-type]

    monkeypatch.setattr(os, "scandir", denying_scandir)
    code, out, err = run(capsys, "scan", str(project))
    assert (code, out) == (2, "")
    assert err.startswith(f"{ERROR_PREFIX}path_not_accessible: ")
    assert "(EACCES)" in err


# --- Scan dispatch and delivery ------------------------------------------------------------


@pytest.mark.trace("T-CLI-003", "T-CLI-014")
@pytest.mark.parametrize("output_format", [None, "text", "json", "markdown"])
def test_scan_runs_one_audit_and_renders_the_requested_format(
    capsys: pytest.CaptureFixture[str],
    project: Path,
    output_format: str | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = snapshot(project)
    real_audit, real_render = repoaudit.cli.run_audit, repoaudit.cli.render_report
    audits = []
    formats = []

    def audit_once(root):
        audits.append(root.path)
        return real_audit(root)

    def render_once(report, chosen):
        formats.append(chosen)
        return real_render(report, chosen)

    monkeypatch.setattr(repoaudit.cli, "run_audit", audit_once)
    monkeypatch.setattr(repoaudit.cli, "render_report", render_once)
    argv = ["scan", str(project)]
    if output_format is not None:
        argv += ["--format", output_format]
    code, out, err = run(capsys, *argv)
    assert (code, err) == (0, "")
    assert audits == [os.path.realpath(project)]
    assert formats == [output_format or "text"]
    if output_format == "json":
        report = json.loads(out)
        assert report["schema_version"] == "1.0"
        assert len(report["rules"]) == 34
    else:
        prefix = "# RepoAudit" if output_format == "markdown" else "RepoAudit"
        assert out.startswith(prefix)
        assert "Disclaimer" in out
    assert snapshot(project) == before


@pytest.mark.trace("T-CLI-014", "T-CLI-013")
def test_scan_with_valid_output_delivers_the_report_on_threshold_failure(
    capsys: pytest.CaptureFixture[str], project: Path, tmp_path: Path
) -> None:
    destination = tmp_path / "report.json"
    before = snapshot(project)
    code, out, err = run(
        capsys,
        "scan",
        str(project),
        "--format",
        "json",
        "--output",
        str(destination),
        "--fail-under",
        "80",
    )
    assert code == 1
    assert out == ""
    assert err == "repoaudit: score 25 is below threshold 80\n"
    summary = json.loads(destination.read_bytes())["summary"]
    assert summary["score"] == 25
    assert summary["threshold_met"] is False
    assert snapshot(project) == before


@pytest.mark.trace("T-CLI-014")
def test_scan_subprocess_exit_code(project: Path) -> None:
    completed = subprocess.run(  # noqa: S603 - runs this package's own entry point
        [sys.executable, "-m", "repoaudit", "scan", str(project)],
        capture_output=True,
        check=False,
        timeout=60,
    )
    assert completed.returncode == 0
    assert completed.stdout.startswith(b"RepoAudit 0.1.0")
    assert completed.stderr == b""


# --- Unexpected failures --------------------------------------------------------------------


def test_internal_errors_are_reported_without_traceback(
    capsys: pytest.CaptureFixture[str], project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(path: str) -> None:
        raise RuntimeError("secret detail that must not be shown")

    monkeypatch.setattr(repoaudit.cli, "validate_root", broken)
    code, out, err = run(capsys, "scan", str(project))
    assert (code, out) == (2, "")
    assert err == (
        f"{ERROR_PREFIX}internal_error: unexpected RuntimeError; please report this as a bug\n"
    )


def test_interrupts_are_reported(
    capsys: pytest.CaptureFixture[str], project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def interrupted(path: str) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(repoaudit.cli, "validate_root", interrupted)
    code, out, err = run(capsys, "scan", str(project))
    assert (code, out) == (2, "")
    assert err == f"{ERROR_PREFIX}interrupted: the run was interrupted\n"
