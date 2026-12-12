"""Links, junctions and reparse points are recorded and never followed (T-LNK-001 to 005).

Symbolic-link tests need the privilege to create symbolic links and skip with the probe's
reason when it is missing. Junction tests run on Windows without privileges.
"""

import os
from pathlib import Path

import pytest

from helpers import fs_caps
from helpers.fault_injection import LstatPatch, fake_status, force_path_mode
from helpers.repo_builder import build
from helpers.secrets_factory import sentinel
from repoaudit.models import EntryKind, Inventory, SkipReason
from repoaudit.paths import RelPath, validate_root
from repoaudit.reader import FileReader
from repoaudit.scanner import (
    FILE_ATTRIBUTE_OFFLINE,
    FILE_ATTRIBUTE_REPARSE_POINT,
    REPARSE_TAG_NAME_SURROGATE,
    scan,
)

IO_REPARSE_TAG_SYMLINK = 0xA000000C
IO_REPARSE_TAG_MOUNT_POINT = 0xA0000003
IO_REPARSE_TAG_DEDUP = 0x80000013
IO_REPARSE_TAG_APPEXECLINK = 0x8000001B


def scan_and_read(root: Path) -> tuple[Inventory, list[bytes]]:
    inventory = scan(validate_root(str(root)))
    reader = FileReader(inventory)
    contents = []
    for entry in inventory.readable_files():
        result = reader.read(entry.path)
        if result.content is not None:
            contents.append(result.content.raw())
    return inventory, contents


def assert_link(inventory: Inventory, name: str) -> None:
    entry = inventory.entry(RelPath((name,)))
    assert entry is not None
    assert entry.kind is EntryKind.LINK
    assert (entry.size, entry.identity) == (None, None)
    reasons = [skip.reason for skip in inventory.skips if skip.path == entry.path]
    assert reasons == [SkipReason.LINK_NOT_FOLLOWED]


@pytest.fixture
def outside(tmp_path: Path) -> Path:
    return build(tmp_path / "outside", {"loot.txt": sentinel("outside"), "sub": {"more.txt": "m"}})


# --- Symbolic links (need privilege) ---------------------------------------------------------


@pytest.mark.trace("T-LNK-001")
def test_file_symlink_is_recorded_and_not_read(tmp_path: Path, outside: Path) -> None:
    fs_caps.require(fs_caps.symlink_skip_reason(tmp_path))
    root = build(tmp_path / "repo", {"own.txt": "x"})
    fs_caps.make_symlink(root / "inner.txt", root / "own.txt")
    fs_caps.make_symlink(root / "outer.txt", outside / "loot.txt")
    inventory, contents = scan_and_read(root)
    assert_link(inventory, "inner.txt")
    assert_link(inventory, "outer.txt")
    assert all(sentinel("outside") not in content for content in contents)
    assert inventory.complete  # links are a policy skip


@pytest.mark.trace("T-LNK-002")
def test_directory_symlink_to_external_directory_is_not_traversed(
    tmp_path: Path, outside: Path
) -> None:
    fs_caps.require(fs_caps.symlink_skip_reason(tmp_path))
    root = build(tmp_path / "repo", {})
    fs_caps.make_symlink(root / "ext", outside, directory=True)
    inventory, contents = scan_and_read(root)
    assert_link(inventory, "ext")
    assert [entry.path.display() for entry in inventory.entries] == ["ext"]
    assert contents == []


@pytest.mark.trace("T-LNK-002")
def test_dangling_symlink_is_recorded(tmp_path: Path) -> None:
    fs_caps.require(fs_caps.symlink_skip_reason(tmp_path))
    root = build(tmp_path / "repo", {})
    fs_caps.make_symlink(root / "dangling", tmp_path / "missing")
    inventory, _ = scan_and_read(root)
    assert_link(inventory, "dangling")


@pytest.mark.trace("T-LNK-004")
def test_symlink_loop_terminates_without_traversal(tmp_path: Path) -> None:
    fs_caps.require(fs_caps.symlink_skip_reason(tmp_path))
    root = build(tmp_path / "repo", {"a": {}})
    fs_caps.make_symlink(root / "a" / "up", root, directory=True)
    fs_caps.make_symlink(root / "self", root / "self")
    inventory, _ = scan_and_read(root)
    assert [entry.path.display() for entry in inventory.entries] == ["a", "a/up", "self"]
    assert inventory.statistics.links_skipped == 2


# --- Junctions (no privilege needed) -----------------------------------------------------------


@pytest.mark.trace("T-LNK-003")
def test_junction_to_external_directory_is_not_traversed(tmp_path: Path, outside: Path) -> None:
    fs_caps.require(fs_caps.junction_skip_reason(tmp_path))
    root = build(tmp_path / "repo", {"own.txt": "x"})
    fs_caps.make_junction(root / "ext", outside)
    inventory, contents = scan_and_read(root)
    assert_link(inventory, "ext")
    assert [entry.path.display() for entry in inventory.entries] == ["ext", "own.txt"]
    assert contents == [b"x"]
    assert inventory.statistics.directories_listed == 1


@pytest.mark.trace("T-LNK-003")
def test_dangling_junction_is_recorded(tmp_path: Path) -> None:
    fs_caps.require(fs_caps.junction_skip_reason(tmp_path))
    target = build(tmp_path / "target", {})
    root = build(tmp_path / "repo", {})
    fs_caps.make_junction(root / "dangling", target)
    os.rmdir(target)
    inventory, _ = scan_and_read(root)
    assert_link(inventory, "dangling")


@pytest.mark.trace("T-LNK-004")
def test_junction_loop_terminates_without_traversal(tmp_path: Path) -> None:
    fs_caps.require(fs_caps.junction_skip_reason(tmp_path))
    root = build(tmp_path / "repo", {"a": {"b": {}}})
    fs_caps.make_junction(root / "a" / "b" / "to-root", root)
    fs_caps.make_junction(root / "a" / "to-parent", root / "a")
    inventory, _ = scan_and_read(root)
    assert [entry.path.display() for entry in inventory.entries] == [
        "a",
        "a/b",
        "a/b/to-root",
        "a/to-parent",
    ]
    assert inventory.statistics.directories_listed == 3


@pytest.mark.trace("T-LNK-003")
def test_excluded_name_on_a_junction_is_a_link_not_an_exclusion(
    tmp_path: Path, outside: Path
) -> None:
    fs_caps.require(fs_caps.junction_skip_reason(tmp_path))
    root = build(tmp_path / "repo", {})
    fs_caps.make_junction(root / "node_modules", outside)
    inventory, _ = scan_and_read(root)
    assert_link(inventory, "node_modules")
    assert inventory.excluded == ()


# --- Reparse points (simulated) ----------------------------------------------------------------


@pytest.mark.trace("T-LNK-005")
@pytest.mark.parametrize("tag", [IO_REPARSE_TAG_SYMLINK, IO_REPARSE_TAG_MOUNT_POINT, 0xA0001234])
@pytest.mark.parametrize("is_directory", [False, True])
def test_name_surrogate_reparse_points_are_links(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tag: int, is_directory: bool
) -> None:
    force_path_mode(monkeypatch)
    assert tag & REPARSE_TAG_NAME_SURROGATE
    root = build(tmp_path / "repo", {"entry": {"x": "y"} if is_directory else "data"})
    validated = validate_root(str(root))
    monkeypatch.setattr(
        os,
        "lstat",
        LstatPatch().on(
            root.resolve() / "entry",
            lambda real: fake_status(
                real,
                # Offline attributes do not matter once the tag marks a link (step 2 first).
                st_file_attributes=FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_OFFLINE,
                st_reparse_tag=tag,
            ),
        ),
    )
    inventory = scan(validated)
    assert_link(inventory, "entry")
    assert inventory.complete


@pytest.mark.trace("T-LNK-005")
@pytest.mark.parametrize("tag", [IO_REPARSE_TAG_DEDUP, IO_REPARSE_TAG_APPEXECLINK, 0])
@pytest.mark.parametrize("is_directory", [False, True])
def test_other_reparse_points_are_unsupported_gaps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tag: int, is_directory: bool
) -> None:
    force_path_mode(monkeypatch)
    root = build(tmp_path / "repo", {"entry": {"x": "y"} if is_directory else "data"})
    validated = validate_root(str(root))
    monkeypatch.setattr(
        os,
        "lstat",
        LstatPatch().on(
            root.resolve() / "entry",
            lambda real: fake_status(
                real, st_file_attributes=FILE_ATTRIBUTE_REPARSE_POINT, st_reparse_tag=tag
            ),
        ),
    )
    inventory = scan(validated)
    entry = inventory.entry(RelPath(("entry",)))
    assert entry.kind is EntryKind.REPARSE_POINT
    assert [(skip.path.display(), skip.reason) for skip in inventory.skips] == [
        ("entry", SkipReason.UNSUPPORTED_REPARSE_POINT)
    ]
    assert inventory.incomplete_reasons == (SkipReason.UNSUPPORTED_REPARSE_POINT,)
    assert [path.display() for path in inventory.incomplete_directories] == (
        ["entry"] if is_directory else []
    )
    assert list(inventory.readable_files()) == []
