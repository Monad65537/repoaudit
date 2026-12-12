"""Report output validation, atomic publication and recovery after write failures."""

import errno
import os
from pathlib import Path

import pytest

from helpers import fs_caps
from helpers.fault_injection import LstatPatch, fake_status, raising
from helpers.secrets_factory import sentinel
from repoaudit import cli, report_output
from repoaudit.cli import main
from repoaudit.errors import ErrorCode, InputError
from repoaudit.paths import validate_output_path, validate_root

ERROR_PREFIX = "repoaudit: error: "


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def snapshot(directory: Path) -> list[str]:
    return sorted(str(path.relative_to(directory)) for path in directory.rglob("*"))


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    (root / "docs").mkdir(parents=True)
    (root / "README.md").write_text("# Example\n", encoding="utf-8")
    return root


def _make_directory_link(link: Path, target: Path) -> None:
    """Use a junction or directory symlink after probing the actual filesystem."""
    junction = fs_caps.junction_skip_reason(link.parent)
    if junction is None:
        fs_caps.make_junction(link, target)
        return
    symlink = fs_caps.symlink_skip_reason(link.parent, directory=True)
    fs_caps.require(f"{junction}; {symlink}" if symlink else None)
    fs_caps.make_symlink(link, target, directory=True)


# --- Output inside the scanned root (T-CLI-005) ---------------------------------------------


@pytest.mark.trace("T-CLI-005")
@pytest.mark.parametrize(
    "relative",
    [
        "report.md",
        "docs/report.md",
        "new-directory/report.md",
        "docs/../report.md",
        "README.md",
    ],
)
def test_output_inside_root_is_rejected(
    capsys: pytest.CaptureFixture[str], project: Path, relative: str
) -> None:
    before = snapshot(project)
    readme = (project / "README.md").read_bytes()
    code, out, err = run(capsys, "scan", str(project), "--output", str(project / relative))
    assert (code, out) == (2, "")
    assert err.startswith(f"{ERROR_PREFIX}output_inside_root: ")
    assert snapshot(project) == before
    assert (project / "README.md").read_bytes() == readme


@pytest.mark.trace("T-CLI-005")
def test_output_relative_to_working_directory_inside_root(
    capsys: pytest.CaptureFixture[str], project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(project / "docs")
    code, _, err = run(capsys, "scan", "..", "--output", "report.md")
    assert code == 2
    assert err.startswith(f"{ERROR_PREFIX}output_inside_root: ")
    code, _, err = run(capsys, "scan", ".", "--output", "../../project/docs/report.md")
    assert code == 2
    assert err.startswith(f"{ERROR_PREFIX}output_inside_root: ")


@pytest.mark.trace("T-CLI-005")
def test_output_inside_root_with_different_letter_case(
    capsys: pytest.CaptureFixture[str], project: Path
) -> None:
    variant = Path(str(project).swapcase())
    fs_caps.require(
        "the file system is case-sensitive" if fs_caps.case_sensitive(project) else None
    )
    assert os.path.samefile(variant, project)
    code, _, err = run(capsys, "scan", str(project), "--output", str(variant / "report.md"))
    assert code == 2
    assert err.startswith(f"{ERROR_PREFIX}output_inside_root: ")


@pytest.mark.trace("T-CLI-005")
def test_output_through_a_link_into_the_root(
    capsys: pytest.CaptureFixture[str], project: Path, tmp_path: Path
) -> None:
    link = tmp_path / "alias"
    _make_directory_link(link, project)
    before = snapshot(project)
    code, _, err = run(capsys, "scan", str(project), "--output", str(link / "report.md"))
    assert code == 2
    assert err.startswith(f"{ERROR_PREFIX}output_inside_root: ")
    assert snapshot(project) == before


@pytest.mark.trace("T-CLI-005")
def test_output_inside_root_detected_by_identity(project: Path, tmp_path: Path) -> None:
    """Check (b) of Section 8.3: an ancestor with the root's identity is rejected even when
    the lexical comparison does not match (as with bind mounts)."""
    root = validate_root(str(project))
    disguised = type(root)(path=str(tmp_path / "elsewhere"), name=root.name, identity=root.identity)
    with pytest.raises(InputError) as caught:
        validate_output_path(str(project / "docs" / "report.md"), disguised)
    assert caught.value.code is ErrorCode.OUTPUT_INSIDE_ROOT


@pytest.mark.trace("T-CLI-005")
def test_output_next_to_root_is_accepted(project: Path, tmp_path: Path) -> None:
    root = validate_root(str(project))
    sibling = tmp_path / "project-report.md"  # shares a name prefix with the root
    assert validate_output_path(str(sibling), root).path == os.path.realpath(sibling)


# --- Invalid output locations (T-CLI-006) ---------------------------------------------------


@pytest.mark.trace("T-CLI-006")
def test_output_is_a_directory(
    capsys: pytest.CaptureFixture[str], project: Path, tmp_path: Path
) -> None:
    destination = tmp_path / "reports"
    destination.mkdir()
    code, out, err = run(capsys, "scan", str(project), "--output", str(destination))
    assert (code, out) == (2, "")
    assert err.startswith(f"{ERROR_PREFIX}output_is_directory: ")
    assert list(destination.iterdir()) == []


@pytest.mark.trace("T-CLI-006")
def test_output_parent_is_missing(
    capsys: pytest.CaptureFixture[str], project: Path, tmp_path: Path
) -> None:
    destination = tmp_path / "missing" / "report.md"
    code, out, err = run(capsys, "scan", str(project), "--output", str(destination))
    assert (code, out) == (2, "")
    assert err.startswith(f"{ERROR_PREFIX}output_parent_missing: ")
    assert not destination.parent.exists()


@pytest.mark.trace("T-CLI-006")
def test_output_parent_is_a_file(
    capsys: pytest.CaptureFixture[str], project: Path, tmp_path: Path
) -> None:
    blocker = tmp_path / "file.txt"
    blocker.write_text("x", encoding="utf-8")
    code, _, err = run(capsys, "scan", str(project), "--output", str(blocker / "report.md"))
    assert code == 2
    assert err.startswith(f"{ERROR_PREFIX}output_parent_missing: ")
    assert blocker.read_text(encoding="utf-8") == "x"


@pytest.mark.trace("T-CLI-006")
def test_empty_output_argument(capsys: pytest.CaptureFixture[str], project: Path) -> None:
    code, _, err = run(capsys, "scan", str(project), "--output=")
    assert code == 2
    assert err.startswith(f"{ERROR_PREFIX}invalid_argument: ")


@pytest.mark.trace("T-CLI-004")
def test_existing_output_file_is_replaced_by_the_complete_report(
    capsys: pytest.CaptureFixture[str], project: Path, tmp_path: Path
) -> None:
    destination = tmp_path / "report.md"
    destination.write_text("previous report\n", encoding="utf-8")
    code, out, err = run(
        capsys, "scan", str(project), "--format", "markdown", "--output", str(destination)
    )
    assert (code, out, err) == (0, "", "")
    expected_code, expected, _ = run(capsys, "scan", str(project), "--format", "markdown")
    assert expected_code == 0
    assert destination.read_bytes() == expected.encode("utf-8")
    assert sorted(path.name for path in tmp_path.iterdir()) == ["project", "report.md"]


@pytest.mark.trace("T-CLI-015")
def test_external_hard_link_is_replaced_without_truncating_scanned_file(
    capsys: pytest.CaptureFixture[str],
    project: Path,
    tmp_path: Path,
) -> None:
    """Replace a real external name of a file with another hard link inside the scan."""
    fs_caps.require(fs_caps.hardlink_skip_reason(tmp_path))
    scanned = project / "README.md"
    before = scanned.read_bytes(), scanned.stat().st_mtime_ns
    output = tmp_path / "report.json"
    os.link(scanned, output)
    assert os.path.samefile(scanned, output)
    assert run(capsys, "scan", str(project), "--output", str(output)) == (0, "", "")
    assert (scanned.read_bytes(), scanned.stat().st_mtime_ns) == before
    assert not os.path.samefile(scanned, output)
    assert output.read_bytes().startswith(b"RepoAudit")


@pytest.mark.trace("T-CLI-005", "T-CLI-015")
@pytest.mark.parametrize("inside", [True, False])
def test_file_symlink_uses_the_resolved_destination(
    capsys: pytest.CaptureFixture[str],
    project: Path,
    tmp_path: Path,
    inside: bool,
) -> None:
    """Use a real symbolic link when permitted by the filesystem."""
    fs_caps.require(fs_caps.symlink_skip_reason(tmp_path))
    destination = project / "README.md" if inside else tmp_path / "external.md"
    destination.write_bytes(b"original\n")
    alias = tmp_path / "alias.md"
    fs_caps.make_symlink(alias, destination)
    code, out, err = run(capsys, "scan", str(project), "--output", str(alias))
    assert out == ""
    assert alias.is_symlink()
    if inside:
        assert code == 2
        assert "output_inside_root" in err
        assert destination.read_bytes() == b"original\n"
    else:
        assert (code, err) == (0, "")
        assert destination.read_bytes().startswith(b"RepoAudit")


@pytest.mark.trace("T-CLI-006", "T-CLI-015")
def test_output_destination_cannot_be_a_fifo(
    capsys: pytest.CaptureFixture[str],
    project: Path,
    tmp_path: Path,
) -> None:
    """Verify a real FIFO is refused before audit where mkfifo is available."""
    fs_caps.require(fs_caps.fifo_skip_reason(tmp_path))
    destination = tmp_path / "fifo"
    os.mkfifo(destination)
    code, out, err = run(capsys, "scan", str(project), "--output", str(destination))
    assert (code, out) == (2, "")
    assert "output_not_accessible" in err
    assert destination.is_fifo()


@pytest.mark.trace("T-CLI-006", "T-CLI-015")
@pytest.mark.parametrize("kind", ["offline", "reparse", "denied"])
def test_unsafe_destination_is_rejected_before_audit(
    capsys: pytest.CaptureFixture[str],
    project: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
) -> None:
    """Simulate attributes or inaccessible metadata for a single output entry."""
    destination = tmp_path / "report.json"
    destination.write_bytes(b"preserve")
    patch = LstatPatch()
    if kind == "denied":
        hook = raising(PermissionError(errno.EACCES, "untrusted system message"))
    else:
        attrs = 0x1000 if kind == "offline" else 0x400

        def hook(status: os.stat_result) -> object:
            return fake_status(status, st_file_attributes=attrs)

    patch.on(destination, hook)
    with monkeypatch.context() as faults:
        faults.setattr(os, "lstat", patch)
        faults.setattr(cli, "run_audit", lambda _: pytest.fail("audit started"))
        code, out, err = run(capsys, "scan", str(project), "--output", str(destination))
    assert (code, out) == (2, "")
    assert "output_not_accessible" in err
    assert "untrusted system message" not in err
    assert destination.read_bytes() == b"preserve"
    assert set(tmp_path.iterdir()) == {project, destination}


@pytest.mark.trace("T-CLI-015", "T-CLI-013")
@pytest.mark.parametrize("stage", ["write", "publish", "interrupt"])
def test_file_failure_preserves_existing_output_and_removes_staging_file(
    capsys: pytest.CaptureFixture[str],
    project: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
) -> None:
    """Inject one failure at the output writer boundary after real exclusive staging."""
    destination = tmp_path / "report.json"
    destination.write_bytes(b"old report")
    original = sentinel("writer").decode()

    def fail(*args: object, **_kwargs: object) -> None:
        if stage == "interrupt":
            raise KeyboardInterrupt(original)
        if stage == "write":
            fd, payload = args
            assert isinstance(fd, int)
            assert isinstance(payload, bytes)
            os.write(fd, payload[:8])
        raise PermissionError(errno.EACCES, original)

    with monkeypatch.context() as patch:
        if stage == "publish":
            patch.setattr(os, "replace", fail)
        else:
            patch.setattr(report_output, "_write_bytes", fail)
        code, out, err = run(
            capsys, "scan", str(project), "--output", str(destination), "--fail-under", "100"
        )
    assert (code, out) == (2, "")
    assert "interrupted" in err if stage == "interrupt" else "output_write_failed" in err
    assert "below threshold" not in err
    assert original not in err
    assert destination.read_bytes() == b"old report"
    assert set(tmp_path.iterdir()) == {project, destination}


@pytest.mark.trace("T-CLI-015")
def test_output_revalidates_the_parent_after_audit(
    capsys: pytest.CaptureFixture[str],
    project: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Simulate concurrent parent replacement between initial validation and report writing."""
    parent = tmp_path / "reports"
    parent.mkdir()
    original = tmp_path / "original"
    run_audit = cli.run_audit

    def change_parent(root):
        outcome = run_audit(root)
        parent.rename(original)
        parent.mkdir()
        return outcome

    monkeypatch.setattr(cli, "run_audit", change_parent)
    code, out, err = run(capsys, "scan", str(project), "--output", str(parent / "report.json"))
    assert (code, out) == (2, "")
    assert "output_write_failed" in err
    assert list(parent.iterdir()) == []
    assert list(original.iterdir()) == []


@pytest.mark.trace("T-CLI-015")
def test_output_revalidates_a_new_destination_before_publication(
    capsys: pytest.CaptureFixture[str],
    project: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Simulate a different writer publishing while this report is still staged."""
    destination = tmp_path / "report.json"
    real_write = report_output._write_bytes

    def concurrent_write(fd: int, payload: bytes) -> None:
        destination.write_bytes(b"another report")
        real_write(fd, payload)

    monkeypatch.setattr(report_output, "_write_bytes", concurrent_write)
    code, out, err = run(capsys, "scan", str(project), "--output", str(destination))
    assert (code, out) == (2, "")
    assert "output_write_failed" in err
    assert destination.read_bytes() == b"another report"
    assert set(tmp_path.iterdir()) == {project, destination}


@pytest.mark.trace("T-CLI-015", "T-SAF-005")
def test_writer_never_opens_an_existing_destination_even_with_a_scanned_file_identity(
    capsys: pytest.CaptureFixture[str],
    project: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Simulate a hard-link identity and observe the writer's real open flags and targets."""
    source = project / "README.md"
    destination = tmp_path / "report.txt"
    destination.write_bytes(b"existing entry")
    before = source.read_bytes()
    status = source.stat()
    metadata = LstatPatch().on(
        destination,
        lambda existing: fake_status(existing, st_dev=status.st_dev, st_ino=status.st_ino),
    )
    opens = []
    real_open = os.open

    def observe(file, flags, mode=0o777, *, dir_fd=None):
        if flags & (os.O_WRONLY | os.O_RDWR):
            opens.append(Path(file).name)
            assert flags & os.O_EXCL
            assert flags & os.O_CREAT
            assert not flags & os.O_TRUNC
        return real_open(file, flags, mode, dir_fd=dir_fd)

    with monkeypatch.context() as patch:
        patch.setattr(os, "lstat", metadata)
        patch.setattr(os, "open", observe)
        assert run(capsys, "scan", str(project), "--output", str(destination)) == (0, "", "")
    assert len(opens) == 1
    assert opens[0].startswith(".repoaudit-")
    assert source.read_bytes() == before
    assert destination.read_bytes().startswith(b"RepoAudit")


@pytest.mark.trace("T-CLI-005", "T-CLI-015")
def test_report_destination_alias_is_rechecked_after_the_audit(
    capsys: pytest.CaptureFixture[str],
    project: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Simulate a directory alias resolving inside the scan after initial validation."""
    parent = tmp_path / "external"
    parent.mkdir()
    destination = parent / "report.txt"
    target = project / "docs" / "report.txt"
    run_audit, realpath = cli.run_audit, os.path.realpath

    def switched(path, *, strict=False):
        return str(target) if os.fspath(path) == str(destination) else realpath(path, strict=strict)

    def rebind(root):
        outcome = run_audit(root)
        monkeypatch.setattr(os.path, "realpath", switched)
        return outcome

    monkeypatch.setattr(cli, "run_audit", rebind)
    code, out, err = run(capsys, "scan", str(project), "--output", str(destination))
    assert (code, out) == (2, "")
    assert "output_write_failed" in err
    assert "output_inside_root" in err
    assert list(parent.iterdir()) == []
    assert list(target.parent.iterdir()) == []
