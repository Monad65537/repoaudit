"""Real descriptor-relative access regressions (T-RG-001, release gate RG-1).

Every test here is *real*: it uses the platform's own ``os.open(..., dir_fd=...)``,
``os.scandir(fd)`` and ``os.stat(..., dir_fd=..., follow_symlinks=False)`` on a real file
system, and substitutes real symbolic links, directories and FIFOs. Each test skips through
the capability probes in ``helpers.fs_caps`` when a primitive is unavailable (for example on
Windows), so a skip here is not evidence for RG-1; only a run that executes these tests on
Linux and macOS is (RG-2). Substitutions happen at deterministic points (between the scan
and the read, or when a listing is closed), so no test depends on timing.

The ``capable`` fixture also proves that the primitives are the interpreter's own built-in
functions (not ``helpers.descriptor_emulation`` or another wrapper) and that the production
mode selection chooses descriptor-relative access. CI runs this module on Linux and macOS
as a separate step and fails the job unless every test in it passed
(``.github/scripts/ci_evidence.py``).
"""

import os
import types
from pathlib import Path

import pytest

from helpers import fs_caps
from helpers.repo_builder import build
from helpers.secrets_factory import sentinel
from repoaudit.limits import ScanLimits
from repoaudit.paths import RelPath, validate_root
from repoaudit.reader import FileReader
from repoaudit.scanner import descriptor_access, require_supported_platform, scan

pytestmark = pytest.mark.trace("T-RG-001")

LIMITS = ScanLimits(max_file_bytes=1_024, max_total_read_bytes=100_000, binary_sniff_bytes=16)
FD_DIRECTORY = Path("/dev/fd")


PRIMITIVES = ("open", "close", "dup", "fstat", "stat", "scandir", "read")


@pytest.fixture
def capable(tmp_path: Path) -> None:
    fs_caps.require(fs_caps.descriptor_access_skip_reason(tmp_path))
    assert descriptor_access()  # the production check agrees with the probe
    assert require_supported_platform() is True  # descriptor mode is selected
    for name in PRIMITIVES:  # real operating-system primitives, not an emulation
        assert isinstance(getattr(os, name), types.BuiltinFunctionType), name


@pytest.fixture
def links(tmp_path: Path, capable: None) -> None:
    fs_caps.require(fs_caps.symlink_skip_reason(tmp_path, directory=True))
    fs_caps.require(fs_caps.symlink_skip_reason(tmp_path))


def open_descriptor_count() -> int | None:
    try:
        return len(os.listdir(FD_DIRECTORY))
    except OSError:
        return None


def p(*parts: str) -> RelPath:
    return RelPath(parts)


def scanned(root: Path) -> tuple:
    inventory = scan(validate_root(str(root)), LIMITS)
    return inventory, FileReader(inventory, LIMITS)


def test_descriptor_relative_access_is_active(
    tmp_path: Path, capable: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real primitives, observed through a recording pass-through. Every directory below
    the root is opened relative to a descriptor with O_DIRECTORY and O_NOFOLLOW, every file
    by one name relative to its parent, and every listing reads a descriptor."""
    root = build(tmp_path / "repo", {"a": {"b": {"f.txt": "x"}}, "g.txt": "y"})
    validated = validate_root(str(root))
    real_open, real_scandir = os.open, os.scandir
    opens: list[tuple[str, int, bool]] = []
    listings: list[object] = []

    def recording_open(path, flags, mode=0o777, *, dir_fd=None):
        opens.append((os.fspath(path), flags, dir_fd is not None))
        return real_open(path, flags, mode, dir_fd=dir_fd)

    def recording_scandir(path="."):
        listings.append(path)
        return real_scandir(path)

    monkeypatch.setattr(os, "open", recording_open)
    monkeypatch.setattr(os, "scandir", recording_scandir)
    inventory = scan(validated, LIMITS)
    reader = FileReader(inventory, LIMITS)
    results = [reader.read(entry.path) for entry in inventory.readable_files()]
    assert [r.skip_reason for r in results] == [None, None]
    assert listings
    assert all(isinstance(item, int) for item in listings)
    directories = [item for item in opens if item[1] & os.O_DIRECTORY]
    files = [item for item in opens if not item[1] & os.O_DIRECTORY]
    assert all(flags & os.O_NOFOLLOW for _, flags, _ in opens)
    assert {name for name, _, relative in directories if not relative} == {validated.path}
    assert {name for name, _, relative in directories if relative} == {"a", "b"}
    assert sorted(name for name, _, _ in files) == ["f.txt", "g.txt"]
    assert all(relative and os.sep not in name for name, _, relative in files)


def test_intermediate_directory_replaced_by_symlink(tmp_path: Path, links: None) -> None:
    """Real. ``a/b`` becomes a link to an external tree between scan and read."""
    marker = sentinel("posix-intermediate")
    outside = build(tmp_path / "outside", {"c": {"f.txt": marker}})
    root = build(tmp_path / "repo", {"a": {"b": {"c": {"f.txt": "inside"}}}})
    _, reader = scanned(root)
    os.rename(root / "a" / "b", tmp_path / "b-moved")
    os.symlink(outside, root / "a" / "b", target_is_directory=True)
    result = reader.read(p("a", "b", "c", "f.txt"))
    assert (result.skip_reason.value, result.bytes_read) == ("changed_during_scan", 0)
    assert result.content is None


def test_final_component_replaced_by_symlink(tmp_path: Path, links: None) -> None:
    """Real. The file becomes a link to an external sentinel between scan and read."""
    marker = sentinel("posix-final")
    external = tmp_path / "outside.txt"
    external.write_bytes(marker)
    root = build(tmp_path / "repo", {"f.txt": "x" * len(marker)})
    _, reader = scanned(root)
    (root / "f.txt").unlink()
    os.symlink(external, root / "f.txt")
    result = reader.read(p("f.txt"))
    assert (result.skip_reason.value, result.bytes_read) == ("changed_during_scan", 0)
    assert result.content is None


def test_root_replaced_by_symlink_after_validation(tmp_path: Path, links: None) -> None:
    """Real. The validated root path becomes a link; nothing beneath it is listed."""
    marker = sentinel("posix-root")
    outside = build(tmp_path / "outside", {"f.txt": marker})
    root = build(tmp_path / "repo", {"f.txt": "x"})
    validated = validate_root(str(root))
    os.rename(root, tmp_path / "repo-moved")
    os.symlink(outside, root, target_is_directory=True)
    inventory = scan(validated, LIMITS)
    assert inventory.entries == ()
    assert [(s.path, s.reason.value) for s in inventory.skips] == [
        (RelPath(), "changed_during_scan")
    ]


def test_directory_replaced_by_symlink_while_listed(
    tmp_path: Path, links: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real file system; the substitution is triggered when the scanner closes the listing
    of ``a``. The directory contributes nothing and the external tree is not listed."""
    outside = build(tmp_path / "outside", {"external.txt": "o"})
    root = build(tmp_path / "repo", {"a": {"one.txt": "1"}, "keep.txt": "k"})
    validated = validate_root(str(root))
    target = os.stat(root / "a", follow_symlinks=False)
    real_scandir = os.scandir

    class Swapping:
        def __init__(self, inner) -> None:
            self.inner = inner

        def __enter__(self):
            return self.inner.__enter__()

        def __exit__(self, *exc: object) -> None:
            self.inner.__exit__(*exc)
            if (root / "a").is_dir() and not (root / "a").is_symlink():
                os.rename(root / "a", tmp_path / "a-moved")
                os.symlink(outside, root / "a", target_is_directory=True)

    def swapping(path: object = "."):
        inner = real_scandir(path)  # type: ignore[arg-type]
        if isinstance(path, int):
            status = os.fstat(path)
            if (status.st_dev, status.st_ino) == (target.st_dev, target.st_ino):
                return Swapping(inner)
        return inner

    monkeypatch.setattr(os, "scandir", swapping)
    inventory = scan(validated, LIMITS)
    assert [entry.path.display() for entry in inventory.entries] == ["a", "keep.txt"]
    assert [(s.path.display(), s.reason.value) for s in inventory.skips] == [
        ("a", "changed_during_scan")
    ]


def test_fifo_substituted_for_a_file_is_not_read(tmp_path: Path, capable: None) -> None:
    """Real. A FIFO in place of a scanned file is refused without blocking."""
    fs_caps.require(fs_caps.fifo_skip_reason(tmp_path))
    root = build(tmp_path / "repo", {"f.txt": "x"})
    _, reader = scanned(root)
    (root / "f.txt").unlink()
    os.mkfifo(root / "f.txt")
    result = reader.read(p("f.txt"))
    assert (result.skip_reason.value, result.bytes_read) == ("changed_during_scan", 0)


def test_ancestor_made_unreadable_after_scan(tmp_path: Path, capable: None) -> None:
    """Real. Permission removed from an ancestor between scan and read is a recorded gap."""
    fs_caps.require(fs_caps.permission_denial_skip_reason(tmp_path))
    root = build(tmp_path / "repo", {"a": {"f.txt": "x"}})
    _, reader = scanned(root)
    os.chmod(root / "a", 0)
    try:
        result = reader.read(p("a", "f.txt"))
    finally:
        os.chmod(root / "a", 0o700)
    assert (result.skip_reason.value, result.bytes_read) == ("permission_denied", 0)


def test_descriptors_are_released(tmp_path: Path, links: None) -> None:
    """Real. Scans and reads, including refused ones, leave no descriptor open."""
    if open_descriptor_count() is None:
        pytest.skip(f"{FD_DIRECTORY} cannot be listed to count open descriptors")
    root = build(tmp_path / "repo", {"a": {"b": {"f.txt": "x"}}, "g.txt": "y"})
    outside = build(tmp_path / "outside", {"f.txt": "o"})
    before = open_descriptor_count()
    for _ in range(3):
        inventory, reader = scanned(root)
        for entry in inventory.readable_files():
            reader.read(entry.path)
    # A fresh reader for the refused read: each file may be requested at most once
    # (SPECIFICATION.md Section 5.4), and the reader above has read every file.
    _, reader = scanned(root)
    os.rename(root / "a" / "b", tmp_path / "b-moved")
    os.symlink(outside, root / "a" / "b", target_is_directory=True)
    assert reader.read(p("a", "b", "f.txt")).skip_reason.value == "changed_during_scan"
    assert open_descriptor_count() == before


def test_deep_tree_is_scanned_with_bounded_descriptors(tmp_path: Path, capable: None) -> None:
    """Real. A tree deeper than typical descriptor budgets per walk is fully read."""
    nested: dict = {"leaf.txt": "x"}
    for _ in range(60):
        nested = {"d": nested}
    root = build(tmp_path / "repo", nested)
    limits = ScanLimits(max_depth=64)
    inventory = scan(validate_root(str(root)), limits)
    reader = FileReader(inventory, limits)
    (leaf,) = list(inventory.readable_files())
    assert reader.read(leaf.path).skip_reason is None
