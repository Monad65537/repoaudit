"""Descriptor-relative traversal and reads under emulated primitives (T-RG-002).

Every test in this module is *simulated*: ``helpers.descriptor_emulation`` stands in for
``os.open(..., dir_fd=...)``, ``os.scandir(fd)`` and ``os.stat(..., dir_fd=...)`` so that the
POSIX code paths of ``scanner.py`` and ``reader.py`` run on every platform. The emulation
does not reproduce kernel guarantees; these tests check control flow, identity checks,
error mapping and descriptor lifecycle only. Real POSIX evidence for RG-1 comes from
``tests/acceptance/test_posix_access.py`` (T-RG-001).
"""

import errno
import os
from pathlib import Path

import pytest

import repoaudit.scanner
from helpers import fs_caps
from helpers.descriptor_emulation import DescriptorEmulator
from helpers.repo_builder import build
from helpers.secrets_factory import sentinel
from repoaudit.audit import run_audit
from repoaudit.cli import main
from repoaudit.errors import ErrorCode, OperationalError
from repoaudit.limits import ScanLimits
from repoaudit.models import Inventory
from repoaudit.paths import RelPath, validate_root
from repoaudit.reader import FileReader
from repoaudit.scanner import scan

pytestmark = pytest.mark.trace("T-RG-002")

LIMITS = ScanLimits(max_file_bytes=64, max_total_read_bytes=10_000, binary_sniff_bytes=16)


def tree(base: Path) -> Path:
    return build(
        base / "repo",
        {
            "README.md": "# Example\n",
            "data.bin": b"\x00\x01" * 8,
            "big.txt": b"y" * 200,
            "a": {"b": {"c": {"deep.txt": "deep\n"}}, "x.txt": "x\n"},
            "node_modules": {"dep": {"i.js": "1\n"}},
            "src": {"pkg": {"mod.py": "x = 1\n"}},
        },
    )


def read_all(root: Path, limits: ScanLimits = LIMITS) -> tuple[Inventory, list[tuple]]:
    inventory = scan(validate_root(str(root)), limits)
    reader = FileReader(inventory, limits)
    results = [reader.read(entry.path) for entry in inventory.readable_files()]
    return inventory, [
        (
            r.path,
            r.classification,
            r.skip_reason,
            r.bytes_read,
            r.content.raw() if r.content else None,
        )
        for r in results
    ]


def describe(inventory: Inventory) -> tuple:
    return (
        [(entry.path, entry.kind, entry.size) for entry in inventory.entries],
        inventory.skips,
        inventory.incomplete_directories,
        inventory.statistics,
    )


def p(*parts: str) -> RelPath:
    return RelPath(parts)


def test_descriptor_mode_matches_path_mode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Simulated. Both access modes produce the same inventory and reads."""
    root = tree(tmp_path)
    path_inventory, path_reads = read_all(root)
    emulator = DescriptorEmulator(monkeypatch)
    inventory, reads = read_all(root)
    assert describe(inventory) == describe(path_inventory)
    assert reads == path_reads
    assert emulator.directory_opens  # the descriptor mode really ran
    assert emulator.open_descriptors == 0  # every descriptor was closed
    assert emulator.peak <= 4  # root, walk parent, walk child (or scandir), file


def test_reads_are_relative_to_verified_parents(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulated. Files are opened by one name relative to a directory token."""
    root = tree(tmp_path)
    emulator = DescriptorEmulator(monkeypatch)
    real_open = emulator.open
    relative: list[tuple[str, bool]] = []

    def spy(path: object, flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
        if not flags & emulator.o_directory:
            relative.append((os.fspath(path), dir_fd is not None))  # type: ignore[arg-type]
        return real_open(path, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(os, "open", spy)
    read_all(root)
    assert relative
    assert all(by_descriptor and os.sep not in name for name, by_descriptor in relative)


def test_ancestor_replaced_by_another_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulated. A renamed ancestor fails its identity check; nothing is read."""
    root = build(tmp_path / "repo", {"dir": {"f.txt": "x"}, "twin": {"f.txt": "x"}})
    emulator = DescriptorEmulator(monkeypatch)
    inventory = scan(validate_root(str(root)), LIMITS)
    reader = FileReader(inventory, LIMITS)
    os.rename(root / "dir", tmp_path / "dir-moved")
    os.rename(root / "twin", root / "dir")
    result = reader.read(p("dir", "f.txt"))
    assert (result.skip_reason.value, result.skip_detail, result.bytes_read) == (
        "changed_during_scan",
        None,
        0,
    )
    assert emulator.file_opens == []
    assert emulator.open_descriptors == 0


def test_ancestor_replaced_by_a_link_is_not_followed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulated primitives, real junction. A link in place of an ancestor is refused by
    the no-follow open; the external sentinel is never opened."""
    fs_caps.require(fs_caps.junction_skip_reason(tmp_path))
    marker = sentinel("descriptor-ancestor")
    outside = build(tmp_path / "outside", {"f.txt": marker})
    root = build(tmp_path / "repo", {"dir": {"f.txt": "x"}})
    emulator = DescriptorEmulator(monkeypatch)
    inventory = scan(validate_root(str(root)), LIMITS)
    reader = FileReader(inventory, LIMITS)
    os.rename(root / "dir", tmp_path / "dir-moved")
    fs_caps.make_junction(root / "dir", outside)
    result = reader.read(p("dir", "f.txt"))
    assert result.skip_reason.value == "changed_during_scan"
    assert result.content is None
    assert emulator.file_opens == []
    assert emulator.open_descriptors == 0


@pytest.mark.parametrize("replacement", ["directory", "other_file"])
def test_final_component_replaced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, replacement: str
) -> None:
    """Simulated. A file replaced after the scan is refused before it is opened."""
    root = build(tmp_path / "repo", {"f.txt": "x", "g.txt": "other"})
    emulator = DescriptorEmulator(monkeypatch)
    inventory = scan(validate_root(str(root)), LIMITS)
    reader = FileReader(inventory, LIMITS)
    (root / "f.txt").unlink()
    if replacement == "directory":
        (root / "f.txt").mkdir()
    else:
        os.rename(root / "g.txt", root / "f.txt")
    result = reader.read(p("f.txt"))
    assert result.skip_reason.value == "changed_during_scan"
    assert emulator.file_opens == []
    assert emulator.open_descriptors == 0


def test_root_replaced_after_validation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Simulated. A different directory at the root path yields a root gap, no entries."""
    root = build(tmp_path / "repo", {"f.txt": "x"})
    validated = validate_root(str(root))
    os.rename(root, tmp_path / "moved")
    build(tmp_path / "repo", {"g.txt": "y"})
    emulator = DescriptorEmulator(monkeypatch)
    inventory = scan(validated, LIMITS)
    assert inventory.entries == ()
    assert [(s.path, s.reason.value) for s in inventory.skips] == [
        (RelPath(), "changed_during_scan")
    ]
    assert inventory.incomplete_directories == (RelPath(),)
    assert emulator.open_descriptors == 0


def test_directory_moved_while_listed_contributes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulated. The post-listing walk detects a directory that left the tree."""
    root = build(tmp_path / "repo", {"a": {"one.txt": "1"}, "keep.txt": "k"})
    emulator = DescriptorEmulator(monkeypatch)
    listing = emulator.scandir

    class Moving:
        def __init__(self, inner) -> None:
            self.inner = inner

        def __enter__(self):
            return self.inner.__enter__()

        def __exit__(self, *exc: object) -> None:
            self.inner.__exit__(*exc)
            if (root / "a").exists():
                os.rename(root / "a", tmp_path / "a-moved")
                (root / "a").mkdir()

    def moving(path: object = "."):
        inner = listing(path)
        if isinstance(path, int) and emulator.directories[path][0].endswith("a"):
            return Moving(inner)
        return inner

    monkeypatch.setattr(os, "scandir", moving)
    inventory = scan(validate_root(str(root)), LIMITS)
    assert [entry.path.display() for entry in inventory.entries] == ["a", "keep.txt"]
    assert [(s.path.display(), s.reason.value) for s in inventory.skips] == [
        ("a", "changed_during_scan")
    ]
    assert emulator.open_descriptors == 0


@pytest.mark.parametrize(
    ("error", "reason", "detail"),
    [
        (OSError(errno.EMFILE, "too many open files"), "io_error", "EMFILE"),
        (PermissionError(errno.EACCES, "denied"), "permission_denied", "EACCES"),
    ],
)
def test_directory_open_failures_are_gaps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: OSError, reason: str, detail: str
) -> None:
    """Simulated. Descriptor exhaustion or denial on one directory is a recorded gap; the
    rest of the tree is scanned and no descriptor leaks."""
    root = build(tmp_path / "repo", {"a": {"one.txt": "1"}, "b": {"two.txt": "2"}})
    emulator = DescriptorEmulator(monkeypatch)
    validated = validate_root(str(root))
    emulator.fail_directory_open[os.path.normcase(os.path.join(validated.path, "a"))] = error
    inventory = scan(validated, LIMITS)
    assert [entry.path.display() for entry in inventory.entries] == ["a", "b", "b/two.txt"]
    assert [(s.path.display(), s.reason.value, s.detail) for s in inventory.skips] == [
        ("a", reason, detail)
    ]
    assert emulator.open_descriptors == 0


def test_unexpected_exception_closes_every_descriptor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulated. A defect raised mid-listing propagates with no descriptor left open."""
    root = build(tmp_path / "repo", {"a": {"b": {"f.txt": "1"}}})
    emulator = DescriptorEmulator(monkeypatch)
    real_stat = emulator.stat

    def exploding(path: object, *, dir_fd: int | None = None, follow_symlinks: bool = True):
        if dir_fd is not None and os.fspath(path) == "f.txt":  # type: ignore[arg-type]
            raise RuntimeError("synthetic defect")
        return real_stat(path, dir_fd=dir_fd, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(os, "stat", exploding)
    with pytest.raises(RuntimeError, match="synthetic defect"):
        scan(validate_root(str(root)), LIMITS)
    assert emulator.open_descriptors == 0


def test_read_errors_close_every_descriptor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulated. A failed read is recorded and its file and directory descriptors closed."""
    root = build(tmp_path / "repo", {"a": {"f.txt": "content"}})
    emulator = DescriptorEmulator(monkeypatch)
    inventory = scan(validate_root(str(root)), LIMITS)
    reader = FileReader(inventory, LIMITS)

    def failing(descriptor: int, size: int) -> bytes:
        raise OSError(errno.EIO, "synthetic read failure")

    monkeypatch.setattr(os, "read", failing)
    result = reader.read(p("a", "f.txt"))
    assert (result.skip_reason.value, result.skip_detail) == ("io_error", "EIO")
    assert emulator.open_descriptors == 0


@pytest.mark.parametrize("shape", ["deep", "wide"])
def test_open_descriptors_stay_bounded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, shape: str
) -> None:
    """Simulated. Deep and wide trees never hold more than four descriptors at once."""
    if shape == "deep":
        nested: dict = {"leaf.txt": "x"}
        for _ in range(40):
            nested = {"d": nested}
        root = build(tmp_path / "repo", nested)
    else:
        root = build(tmp_path / "repo", {f"d{i:03d}": {"f.txt": "x"} for i in range(150)})
    emulator = DescriptorEmulator(monkeypatch)
    limits = ScanLimits(max_depth=64)
    _, reads = read_all(root, limits)
    assert reads
    assert all(read[2] is None for read in reads)
    assert 2 <= emulator.peak <= 4
    assert emulator.open_descriptors == 0


def test_cli_report_is_identical_in_both_modes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Simulated. The public report does not depend on the access mode."""
    root = tree(tmp_path)
    assert main(["scan", str(root), "--format", "json"]) == 0
    path_report = capsys.readouterr().out
    emulator = DescriptorEmulator(monkeypatch)
    assert main(["scan", str(root), "--format", "json"]) == 0
    assert capsys.readouterr().out == path_report
    assert emulator.open_descriptors == 0


def test_posix_without_descriptor_primitives_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulated platform. RG-1 forbids a silent fallback to path-based access on POSIX."""
    root = build(tmp_path / "repo", {"f.txt": "x"})
    validated = validate_root(str(root))
    monkeypatch.setattr(repoaudit.scanner, "POSIX", True)
    monkeypatch.setattr(repoaudit.scanner, "descriptor_access", lambda: False)
    with pytest.raises(OperationalError) as caught:
        run_audit(validated)
    assert caught.value.code is ErrorCode.UNSUPPORTED_PLATFORM


def test_cli_refuses_posix_without_descriptor_primitives(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Simulated platform. The public CLI exits 2 with ``unsupported_platform`` before any
    report is written, and never falls back to path-based access."""
    root = build(tmp_path / "repo", {"f.txt": "x"})
    monkeypatch.setattr(repoaudit.scanner, "POSIX", True)
    monkeypatch.setattr(repoaudit.scanner, "descriptor_access", lambda: False)
    assert main(["scan", str(root)]) == 2
    out, err = capsys.readouterr()
    assert out == ""
    assert err == (
        "repoaudit: error: unsupported_platform: "
        "this platform does not provide descriptor-relative file access\n"
    )


class _DescriptorTable:
    """Simulated ``/dev/fd``: a listing whose length follows ``os.open``/``os.close``."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, *, tracks: bool) -> None:
        self.count = 3
        real_open, real_close, real_listdir = os.open, os.close, os.listdir

        def opening(*args: object, **kwargs: object) -> int:
            descriptor = real_open(*args, **kwargs)  # type: ignore[arg-type]
            self.count += 1 if tracks else 0
            return descriptor

        def closing(descriptor: int) -> None:
            real_close(descriptor)
            self.count -= 1 if tracks else 0

        def listing(path: object = ".") -> list[str]:
            if path == fs_caps.DESCRIPTOR_DIRECTORY:
                return [str(number) for number in range(self.count)]
            return real_listdir(path)  # type: ignore[arg-type]

        monkeypatch.setattr(os, "open", opening)
        monkeypatch.setattr(os, "close", closing)
        monkeypatch.setattr(os, "listdir", listing)


def test_descriptor_count_probe_accepts_a_tracking_listing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulated ``/dev/fd`` that follows opens and closes: the probe allows counting."""
    _DescriptorTable(monkeypatch, tracks=True)
    assert fs_caps.descriptor_count_skip_reason(tmp_path) is None
    assert list(tmp_path.iterdir()) == []  # the probe removes its scratch directory


def test_descriptor_count_probe_rejects_a_static_listing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulated ``/dev/fd`` that lists but does not follow opens: counting would prove
    nothing, so the probe reports a reason (a mandatory POSIX test would then fail RG-1)."""
    _DescriptorTable(monkeypatch, tracks=False)
    assert fs_caps.descriptor_count_skip_reason(tmp_path) == (
        "/dev/fd does not track this process's open descriptors"
    )


def test_descriptor_count_probe_rejects_an_unlistable_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulated: ``/dev/fd`` cannot be listed."""
    real_listdir = os.listdir

    def denying(path: object = ".") -> list[str]:
        if path == fs_caps.DESCRIPTOR_DIRECTORY:
            raise FileNotFoundError(errno.ENOENT, "absent")
        return real_listdir(path)  # type: ignore[arg-type]

    monkeypatch.setattr(os, "listdir", denying)
    assert fs_caps.descriptor_count_skip_reason(tmp_path) == (
        "/dev/fd cannot be listed to count open descriptors (FileNotFoundError)"
    )
