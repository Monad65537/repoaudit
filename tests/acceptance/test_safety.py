"""Safety and privacy of the internal analyzer-to-scoring path on synthetic trees."""

import builtins
import io
import json
import os
import pickle
import socket
import subprocess
from collections.abc import Iterator
from contextlib import AbstractContextManager
from dataclasses import asdict
from pathlib import Path

import pytest

from helpers.audit_helpers import audit, result, verdict
from helpers.repo_builder import build, snapshot
from helpers.secrets_factory import aws_access_key_id, sentinel
from repoaudit.audit import run_audit
from repoaudit.cli import main
from repoaudit.paths import validate_root


@pytest.mark.trace("T-SAF-001", "T-SAF-002", "T-SAF-003", "T-SAF-005")
@pytest.mark.parametrize("public", [False, True], ids=["internal", "cli"])
def test_pipeline_opens_eligible_files_once_without_writes_execution_or_network(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    public: bool,
) -> None:
    """Real scan and file reads, with execution and network calls guarded."""
    script = "from pathlib import Path\nPath('executed').write_text('synthetic')\n"
    root = build(
        tmp_path / "repo",
        {
            "README.md": "x",
            "setup.py": script,
            "src": {"plugin.py": script, ".git": "worktree pointer"},
            ".git": {"hooks": {"pre-commit": script}},
            ".husky": {"pre-commit": script},
            "package.json": '{"scripts":{"test":"python setup.py"}}',
            ".gitlab-ci.yml": "script: python setup.py\n",
        },
    )
    before = snapshot(root)
    validated = validate_root(str(root))
    opens, listings = [], []
    real_open, real_scandir, real_dup = os.open, os.scandir, os.dup
    directory_flag = getattr(os, "O_DIRECTORY", 0)
    # Descriptor mode (POSIX): directory descriptors are mapped back to relative paths so
    # that both access modes are checked against the same expectations.
    directories: dict[int, str] = {}

    def relative(path: str, dir_fd: int | None) -> str:
        if dir_fd is None:
            return Path(path).relative_to(root).as_posix()
        parent = directories[dir_fd]
        return path if parent == "." else f"{parent}/{path}"

    def guarded_open(path: str, flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
        assert flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND) == 0
        name = relative(path, dir_fd)
        descriptor = real_open(path, flags, mode, dir_fd=dir_fd)
        if directory_flag and flags & directory_flag:
            directories[descriptor] = name
        else:
            opens.append(name)
        return descriptor

    def guarded_dup(descriptor: int) -> int:
        duplicate = real_dup(descriptor)
        directories[duplicate] = directories[descriptor]
        return duplicate

    def guarded_scandir(path: str | int) -> AbstractContextManager[Iterator[os.DirEntry[str]]]:
        listings.append(directories[path] if isinstance(path, int) else relative(path, None))
        return real_scandir(path)

    def forbidden(*_: object, **__: object) -> None:
        pytest.fail("audit called a forbidden I/O or execution API")

    with monkeypatch.context() as patch:
        patch.setattr(os, "open", guarded_open)
        patch.setattr(os, "scandir", guarded_scandir)
        patch.setattr(os, "dup", guarded_dup)
        for owner, name in (
            (builtins, "open"),
            (io, "open"),
            (socket, "socket"),
            (socket, "create_connection"),
            (subprocess, "Popen"),
            (os, "system"),
            (os, "popen"),
            (os, "startfile"),
            (os, "fork"),
            (os, "posix_spawn"),
        ):
            patch.setattr(owner, name, forbidden, raising=False)
        if public:
            exit_code = main(["scan", str(root), "--format", "json"])
        else:
            outcome = run_audit(validated)
    assert opens == [
        ".gitlab-ci.yml",
        "README.md",
        "package.json",
        "setup.py",
        ".husky/pre-commit",
        "src/plugin.py",
    ]
    assert listings == (["."] if public else []) + [".", ".husky", "src"]
    assert snapshot(root) == before
    if public:
        assert exit_code == 0
        report = json.loads(capsys.readouterr().out)
        runner = next(row for row in report["rules"] if row["id"] == "TST-003")
        assert (runner["status"], runner["basis"]) == ("pass", "evidence_found")
        assert report["scan"]["complete"]
    else:
        assert verdict(outcome, "TST-003") == ("pass", "evidence_found")
        assert outcome.scan_complete


@pytest.mark.trace("T-SAF-008", "T-SEC-006")
def test_outcome_and_parser_diagnostics_contain_no_secret_values_or_absolute_root(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    key = aws_access_key_id()
    partial = key[4:16]
    payload = sentinel("parser").decode()
    root = build(
        tmp_path / "repo",
        {
            "README.md": f"# Demo\n{key}\n",
            "pyproject.toml": f'{payload} = "{key}"\n[bad\n',
            "package.json": f'{{"{key}": "{payload}"}}',
            ".gitlab-ci.yml": f"uses: org/project@{key}\n",
            "src": {"settings.py": f"token = {key}\n"},
        },
    )
    outcome = audit(root)
    dumps = (
        repr(outcome),
        str(outcome),
        json.dumps(asdict(outcome), ensure_ascii=False),
        pickle.dumps(outcome).decode("latin-1"),
        caplog.text,
        *capsys.readouterr(),
    )
    for rendered in dumps:
        assert key not in rendered
        assert partial not in rendered
        assert payload not in rendered
        assert str(tmp_path) not in rendered
        assert tmp_path.as_posix() not in rendered
    assert outcome.target_name == "repo"
    assert len(result(outcome, "SEC-002").findings) == 5
    assert [(item.path.display(), item.code, item.detail) for item in outcome.diagnostics] == [
        ("pyproject.toml", "malformed_file", "TOML"),
    ]


@pytest.mark.trace("T-SAF-008", "T-PTH-003")
def test_filename_escaping_is_separate_from_content_redaction(tmp_path: Path) -> None:
    value_in_filename = aws_access_key_id()
    raw_name = f"test_\u2060{value_in_filename}.py"
    root = build(tmp_path / "repo", {raw_name: ""})
    outcome = audit(root)
    evidence = result(outcome, "TST-001").evidence
    assert evidence == (f"test_\\u2060{value_in_filename}.py",)
    assert "\u2060" not in evidence[0]
    assert value_in_filename in evidence[0]  # L16 permits disclosure of names.
    assert verdict(outcome, "SEC-002") == ("pass", "no_violation")


@pytest.mark.trace("T-SEC-003", "T-SAF-008")
@pytest.mark.parametrize("format_name", ["text", "json", "markdown"])
def test_cli_reports_redact_potential_secrets_and_parser_input(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    format_name: str,
) -> None:
    sensitive = aws_access_key_id()
    parser_input = sentinel("malformed").decode()
    repository = build(
        tmp_path / "repo",
        {
            "src": {"settings.py": f'KEY = "{sensitive}"\n'},
            "package.json": f'{{\n  "metadata": "{parser_input} {sensitive}",\n bad\n}}',
        },
    )
    before = snapshot(repository)
    assert main(["scan", str(repository), "--format", format_name, "--fail-under", "100"]) == 1
    out, err = capsys.readouterr()
    assert "Potential secret" in out
    assert "malformed_file" in out.replace("\\", "")
    assert "JSON (line 3)" in out.replace("\\", "")
    assert "settings.py" in out.replace("\\", "")
    assert "below threshold 100" in err
    for stream in (out, err):
        assert sensitive not in stream
        assert sensitive[4:16] not in stream
        assert parser_input not in stream
        assert str(tmp_path) not in stream
    assert snapshot(repository) == before


@pytest.mark.trace("T-SEC-003", "T-RPT-006")
def test_cli_syntax_and_threshold_diagnostics_do_not_echo_invalid_values(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    key = aws_access_key_id()
    root = build(tmp_path / "repo", {})
    for argument, code in (("--format", "invalid_argument"), ("--fail-under", "invalid_threshold")):
        assert main(["scan", str(root), argument, f"{key}\x1b[31m\n# Injected"]) == 2
        out, err = capsys.readouterr()
        assert out == ""
        assert f"repoaudit: error: {code}:" in err
        assert key not in err
        assert "\x1b" not in err
        assert "Injected" not in err
