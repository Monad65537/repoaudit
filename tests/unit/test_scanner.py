"""Traversal order, limits, gaps and special entries.

Covers T-SCN-001, T-SCN-005 to T-SCN-008, T-SCN-010 to T-SCN-016 and T-LNK-007. Tests marked
"simulated" use the fault-injection helpers; all others use real file-system objects.
"""

import errno
import os
import shutil
import stat
from pathlib import Path

import pytest

from helpers import fs_caps
from helpers.fault_injection import LstatPatch, ScandirPatch, fake_status, force_path_mode, raising
from helpers.repo_builder import build, nested
from repoaudit.limits import ScanLimits
from repoaudit.models import EntryKind, Inventory, SkipReason
from repoaudit.paths import RelPath, ScanRoot, validate_root
from repoaudit.scanner import (
    FILE_ATTRIBUTE_OFFLINE,
    FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS,
    FILE_ATTRIBUTE_RECALL_ON_OPEN,
    scan,
)


def run(root: Path | ScanRoot, **limits: int) -> Inventory:
    """Scan ``root``; pass a validated ``ScanRoot`` when ``os`` functions are patched, so
    that validation itself is not affected by the patch."""
    validated = root if isinstance(root, ScanRoot) else validate_root(str(root))
    return scan(validated, ScanLimits(**limits) if limits else ScanLimits())


def paths(inventory: Inventory) -> list[str]:
    return [entry.path.display() for entry in inventory.entries]


def skips(inventory: Inventory) -> list[tuple[str, str, str | None]]:
    return [(skip.path.display(), skip.reason.value, skip.detail) for skip in inventory.skips]


def incomplete(inventory: Inventory) -> list[str]:
    return [path.display() for path in inventory.incomplete_directories]


# --- Order and determinism (T-SCN-001) -------------------------------------------------------


@pytest.mark.trace("T-SCN-001")
def test_order_is_independent_of_creation_order(tmp_path: Path) -> None:
    names = ["b.txt", "C.txt", "a", "a.txt", "B", "_x", "\u00e9.txt", "Z"]
    first = build(tmp_path / "one", {name: "x" if "." in name else {"f": "y"} for name in names})
    second = build(
        tmp_path / "two", {name: "x" if "." in name else {"f": "y"} for name in reversed(names)}
    )
    one, two = run(first), run(second)
    assert paths(one) == paths(two)
    assert paths(one) == [
        "B", "B/f", "C.txt", "Z", "Z/f", "_x", "_x/f", "a", "a/f", "a.txt", "b.txt", "\u00e9.txt",
    ]  # fmt: skip
    assert [(e.kind, e.size) for e in one.entries] == [(e.kind, e.size) for e in two.entries]
    assert one.statistics == two.statistics


@pytest.mark.trace("T-SCN-001")
def test_repeated_scans_of_an_unchanged_tree_are_equal(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", {"src": {"m.py": "x", "pkg": {"n.py": "y"}}, "README": "r"})
    assert run(root) == run(root)


@pytest.mark.trace("T-SCN-001")
def test_traversal_is_breadth_first(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    force_path_mode(monkeypatch)
    root = build(tmp_path / "repo", {"a": {"aa": {"x": "1"}}, "b": {"y": "2"}, "c": {}})
    validated = validate_root(str(root))
    listed: list[str] = []
    real = os.scandir

    def recording(path: object = ".") -> object:
        listed.append(Path(os.fspath(path)).relative_to(root.resolve()).as_posix())  # type: ignore[arg-type]
        return real(path)  # type: ignore[arg-type]

    monkeypatch.setattr(os, "scandir", recording)
    run(validated)
    assert listed == [".", "a", "b", "c", "a/aa"]


# --- Depth limit (T-SCN-005) -----------------------------------------------------------------


@pytest.mark.trace("T-SCN-005")
@pytest.mark.parametrize(
    ("max_depth", "listed_dirs", "limited"),
    [
        (2, 3, "d/d/d"),  # depth 3 directory is above the limit
        (3, 4, "d/d/d/d"),
        (4, 5, None),  # every directory is within the limit (deepest has depth 4)
    ],
)
def test_depth_limit_boundaries(
    tmp_path: Path, max_depth: int, listed_dirs: int, limited: str | None
) -> None:
    root = build(tmp_path / "repo", nested(4, {"leaf.txt": "x"}))
    inventory = run(root, max_depth=max_depth)
    assert inventory.statistics.directories_listed == listed_dirs
    if limited is None:
        assert inventory.complete
        assert "d/d/d/d/leaf.txt" in paths(inventory)
    else:
        assert skips(inventory) == [(limited, "depth_limit", None)]
        assert incomplete(inventory) == [limited]
        assert limited in paths(inventory)  # recorded, not listed
        assert not inventory.complete
        assert inventory.incomplete_reasons == (SkipReason.DEPTH_LIMIT,)


@pytest.mark.trace("T-SCN-005")
def test_files_directly_below_the_depth_limit_are_recorded(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", {"a": {"b": {"file.txt": "x"}}})
    inventory = run(root, max_depth=2)
    assert paths(inventory) == ["a", "a/b", "a/b/file.txt"]
    assert inventory.entry(RelPath(("a", "b", "file.txt"))).depth == 3
    assert inventory.complete


@pytest.mark.trace("T-SCN-005")
def test_deep_tree_is_bounded(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", nested(40, {"leaf.txt": "x"}, name="n"))
    inventory = run(root, max_depth=5)
    assert inventory.statistics.directories_listed == 6  # root and depths 1 to 5
    assert incomplete(inventory) == ["n/n/n/n/n/n"]


# --- Entry limit (T-SCN-006, T-SCN-016) --------------------------------------------------------

LIMIT_TREE = {"a": {"1": "x", "2": "x", "3": "x"}, "b": {"4": "x", "5": "x"}, "c.txt": "x"}


@pytest.mark.trace("T-SCN-006", "T-SCN-016")
@pytest.mark.parametrize(
    ("max_entries", "expected_paths", "limited", "examined"),
    [
        (9, ["a", "a/1", "a/2", "a/3", "b", "b/4", "b/5", "c.txt"], [], 8),
        (8, ["a", "a/1", "a/2", "a/3", "b", "b/4", "b/5", "c.txt"], [], 8),
        (7, ["a", "a/1", "a/2", "a/3", "b", "c.txt"], ["b"], 8),
        (6, ["a", "a/1", "a/2", "a/3", "b", "c.txt"], ["b"], 7),
        (5, ["a", "b", "c.txt"], ["a", "b"], 6),
        (3, ["a", "b", "c.txt"], ["a", "b"], 4),
        (2, [], ["."], 3),
    ],
)
def test_entry_limit_boundaries(
    tmp_path: Path,
    max_entries: int,
    expected_paths: list[str],
    limited: list[str],
    examined: int,
) -> None:
    root = build(tmp_path / "repo", LIMIT_TREE)
    inventory = run(root, max_entries=max_entries, max_directory_entries=min(max_entries, 10))
    assert paths(inventory) == expected_paths
    assert [path for path, reason, _ in skips(inventory) if reason == "entry_limit"] == limited
    assert incomplete(inventory) == limited
    assert inventory.complete is (not limited)
    assert inventory.statistics.entries_examined == examined
    assert examined <= max_entries + 1  # work is bounded, not only the retained entries


@pytest.mark.trace("T-SCN-006")
def test_empty_directory_is_listed_when_the_budget_is_exactly_used(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", {"empty": {}, "f.txt": "x"})
    inventory = run(root, max_entries=2, max_directory_entries=2)
    assert inventory.complete
    assert inventory.statistics.directories_listed == 2


@pytest.mark.trace("T-SCN-016")
def test_excluded_entries_consume_the_entry_budget_but_not_their_contents(tmp_path: Path) -> None:
    root = build(
        tmp_path / "repo",
        {"node_modules": {f"m{index}.js": "x" for index in range(200)}, ".git": {"HEAD": "x"}},
    )
    build(root, {"vendor": {"v.txt": "x"}})
    inventory = run(root, max_entries=3, max_directory_entries=3)
    assert inventory.complete
    assert inventory.statistics.entries_examined == 3
    assert inventory.statistics.directories_excluded == 3


@pytest.mark.trace("T-SCN-016")
def test_many_excluded_directories_exhaust_the_budget(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", {"src": {f"build{index:03}": {} for index in range(50)}})
    build(root / "src", {"build": {"x": "y"}, "dist": {"x": "y"}})
    inventory = run(root, max_entries=20, max_directory_entries=20)
    assert incomplete(inventory) == ["src"]
    assert skips(inventory) == [("src", "entry_limit", None)]


# --- Directory entry limit (T-SCN-007, T-SCN-016) ------------------------------------------------


@pytest.mark.trace("T-SCN-007")
@pytest.mark.parametrize(("count", "listed"), [(4, True), (5, True), (6, False)])
def test_directory_entry_limit_boundaries(tmp_path: Path, count: int, listed: bool) -> None:
    root = build(
        tmp_path / "repo",
        {"wide": {f"f{index}": "x" for index in range(count)}, "z": {"after.txt": "x"}},
    )
    inventory = run(root, max_directory_entries=5)
    assert ("wide/f0" in paths(inventory)) is listed
    assert "z/after.txt" in paths(inventory)  # traversal continues after a rejected directory
    if listed:
        assert inventory.complete
    else:
        assert skips(inventory) == [("wide", "directory_entry_limit", None)]
        assert incomplete(inventory) == ["wide"]


@pytest.mark.trace("T-SCN-007", "T-SCN-016")
def test_wide_directory_work_is_bounded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    force_path_mode(monkeypatch)
    root = build(tmp_path / "repo", {"wide": {f"f{index:04}": "" for index in range(1000)}})
    patch = ScandirPatch()
    monkeypatch.setattr(os, "scandir", patch)
    inventory = run(root, max_directory_entries=10)
    assert incomplete(inventory) == ["wide"]
    assert patch.yielded == 1 + 11  # the root's single entry, then max_directory_entries + 1
    assert inventory.statistics.entries_examined == 12


@pytest.mark.trace("T-SCN-007")
def test_rejected_listing_is_independent_of_listing_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    force_path_mode(monkeypatch)
    root = build(tmp_path / "repo", {"wide": {f"f{index}": "x" for index in range(8)}})
    baseline = run(root, max_directory_entries=5)
    real = os.scandir

    class Reversed:
        def __init__(self, path: object) -> None:
            with real(path) as iterator:  # type: ignore[arg-type]
                self.items = sorted(iterator, key=lambda item: item.name, reverse=True)

        def __enter__(self) -> "Reversed":
            return self

        def __exit__(self, *exc: object) -> None:
            return None

        def __iter__(self):
            return iter(self.items)

    monkeypatch.setattr(os, "scandir", Reversed)
    assert run(root, max_directory_entries=5) == baseline


# --- Listing errors (T-SCN-008, T-SCN-012) --------------------------------------------------------


@pytest.mark.trace("T-SCN-008", "T-SCN-012")
def test_permission_denied_listing_is_a_gap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulated: the listing of ``locked`` fails with EACCES and a localized message."""
    force_path_mode(monkeypatch)
    root = build(tmp_path / "repo", {"locked": {"secret.txt": "x"}, "open": {"a.txt": "x"}})
    patch = ScandirPatch().fail(
        root.resolve() / "locked", PermissionError(errno.EACCES, "Odmowa dostępu")
    )
    monkeypatch.setattr(os, "scandir", patch)
    inventory = run(root)
    assert skips(inventory) == [("locked", "permission_denied", "EACCES")]
    assert incomplete(inventory) == ["locked"]
    assert "open/a.txt" in paths(inventory)
    assert "Odmowa" not in repr(inventory)
    assert not inventory.complete


@pytest.mark.trace("T-SCN-008")
def test_permission_denied_listing_real_chmod(tmp_path: Path) -> None:
    """Real: requires a platform where removing permissions prevents listing."""
    fs_caps.require(fs_caps.permission_denial_skip_reason(tmp_path))
    root = build(tmp_path / "repo", {"locked": {"secret.txt": "x"}})
    os.chmod(root / "locked", 0)
    try:
        inventory = run(root)
    finally:
        os.chmod(root / "locked", stat.S_IRWXU)
    assert skips(inventory) == [("locked", "permission_denied", "EACCES")]


@pytest.mark.trace("T-SCN-012")
@pytest.mark.parametrize(
    ("error", "reason", "detail"),
    [
        (OSError(errno.EIO, "Błąd wejścia/wyjścia"), "io_error", "EIO"),
        (PermissionError(errno.EPERM, "not permitted"), "permission_denied", "EPERM"),
        (OSError(errno.EMFILE, "too many"), "io_error", "EMFILE"),
        (OSError("no errno"), "io_error", None),
    ],
)
def test_errors_while_listing_discard_the_partial_listing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: OSError, reason: str, detail: str | None
) -> None:
    """Simulated: the listing fails after two names were already returned."""
    force_path_mode(monkeypatch)
    root = build(tmp_path / "repo", {"dir": {"a": "x", "b": "x", "c": "x"}})
    patch = ScandirPatch().fail(root.resolve() / "dir", error, after=2)
    monkeypatch.setattr(os, "scandir", patch)
    inventory = run(root)
    expected_detail = detail if detail is not None else "UNKNOWN"
    assert skips(inventory) == [("dir", reason, expected_detail)]
    assert paths(inventory) == ["dir"]  # no partial listing
    assert inventory.statistics.entries_examined == 1 + 2


# --- Entries that change after listing (T-SCN-014, T-SCN-015) ------------------------------------


@pytest.mark.trace("T-SCN-014")
def test_entry_removed_after_listing_real(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Real removal, triggered at a fixed point: when the root listing is closed."""
    force_path_mode(monkeypatch)
    root = build(tmp_path / "repo", {"gone.txt": "x", "kept.txt": "y"})
    validated = validate_root(str(root))
    patch = ScandirPatch().when_closed(root.resolve(), lambda: (root / "gone.txt").unlink())
    monkeypatch.setattr(os, "scandir", patch)
    inventory = run(validated)
    assert paths(inventory) == ["kept.txt"]
    assert skips(inventory) == [("gone.txt", "changed_during_scan", "ENOENT")]
    assert incomplete(inventory) == ["."]
    assert not inventory.complete


@pytest.mark.trace("T-SCN-014")
def test_inaccessible_entry_after_listing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Simulated: lstat of one entry fails with EACCES."""
    force_path_mode(monkeypatch)
    root = build(tmp_path / "repo", {"sub": {"x.txt": "x", "y.txt": "y"}})
    patch = LstatPatch().on(
        root.resolve() / "sub" / "x.txt", raising(PermissionError(errno.EACCES, "denied"))
    )
    monkeypatch.setattr(os, "lstat", patch)
    inventory = run(root)
    assert skips(inventory) == [("sub/x.txt", "permission_denied", "EACCES")]
    assert incomplete(inventory) == ["sub"]
    assert paths(inventory) == ["sub", "sub/y.txt"]


@pytest.mark.trace("T-SCN-015")
def test_directory_replaced_by_junction_before_listing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real swap at a fixed point: right after ``a`` was classified as a directory."""
    force_path_mode(monkeypatch)
    fs_caps.require(fs_caps.junction_skip_reason(tmp_path))
    from helpers.secrets_factory import sentinel

    outside = build(tmp_path / "outside", {"loot.txt": sentinel("swap").decode()})
    root = build(tmp_path / "repo", {"a": {"own.txt": "x"}})
    target = root.resolve() / "a"
    swapped: list[bool] = []

    def swap_after(status: os.stat_result) -> os.stat_result:
        if not swapped:
            swapped.append(True)
            os.rename(target, root / "a-moved")
            fs_caps.make_junction(target, outside)
        return status

    monkeypatch.setattr(os, "lstat", LstatPatch().on(target, swap_after))
    inventory = run(root)
    assert swapped == [True]
    assert ("a", "changed_during_scan", None) in skips(inventory)
    assert "a" in incomplete(inventory)
    assert all("loot" not in path for path in paths(inventory))


@pytest.mark.trace("T-SCN-015")
def test_directory_replaced_while_listed_is_discarded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real swap at a fixed point: when the listing of ``a`` is closed, ``a`` is replaced
    by a different real directory, so the post-listing identity check fails."""
    force_path_mode(monkeypatch)
    root = build(tmp_path / "repo", {"a": {"own.txt": "x"}, "other": {"foreign.txt": "y"}})

    def replace() -> None:
        os.rename(root / "a", root / "a-old")
        os.rename(root / "other", root / "a")

    patch = ScandirPatch().when_closed(root.resolve() / "a", replace)
    monkeypatch.setattr(os, "scandir", patch)
    inventory = run(root)
    assert ("a", "changed_during_scan", None) in skips(inventory)
    assert "a/own.txt" not in paths(inventory)
    assert "a/foreign.txt" not in paths(inventory)


@pytest.mark.trace("T-SCN-015")
def test_root_replaced_after_validation(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", {"a.txt": "x"})
    validated = validate_root(str(root))
    os.rename(root, tmp_path / "repo-old")
    build(tmp_path / "repo", {"b.txt": "y"})
    inventory = scan(validated)
    assert paths(inventory) == []
    assert skips(inventory) == [(".", "changed_during_scan", None)]
    assert incomplete(inventory) == ["."]


# --- Special and offline entries (T-SCN-010, T-SCN-011) -----------------------------------------


@pytest.mark.trace("T-SCN-010")
def test_special_file_is_recorded_and_never_opened_simulated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    force_path_mode(monkeypatch)
    root = build(tmp_path / "repo", {"pipe": "", "normal.txt": "x"})
    patch = LstatPatch().on(
        root.resolve() / "pipe",
        lambda real: fake_status(real, st_mode=stat.S_IFIFO | 0o644),
    )
    monkeypatch.setattr(os, "lstat", patch)
    inventory = run(root)
    assert inventory.entry(RelPath(("pipe",))).kind is EntryKind.SPECIAL
    assert skips(inventory) == [("pipe", "special_file", None)]
    assert inventory.complete  # policy skip
    assert inventory.statistics.special_files_skipped == 1
    assert [entry.path.display() for entry in inventory.readable_files()] == ["normal.txt"]


@pytest.mark.trace("T-SCN-010")
def test_real_fifo_is_recorded_and_never_opened(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real FIFO. Directory descriptors (descriptor-relative mode) may be opened; nothing
    else may be, so the FIFO is never opened and the scan cannot block on it."""
    fs_caps.require(fs_caps.fifo_skip_reason(tmp_path))
    root = build(tmp_path / "repo", {})
    os.mkfifo(root / "pipe")  # type: ignore[attr-defined]
    opened: list[object] = []
    real_open = os.open
    directory_flag = getattr(os, "O_DIRECTORY", 0)

    def recording(path: object, flags: int, *args: object, **kwargs: object) -> int:
        if not (directory_flag and flags & directory_flag):
            opened.append(path)
        return real_open(path, flags, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(os, "open", recording)
    inventory = run(root)
    assert skips(inventory) == [("pipe", "special_file", None)]
    assert opened == []


@pytest.mark.trace("T-SCN-011")
def test_offline_file_is_a_gap_and_never_opened_real(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real: the Windows offline attribute is set on a real file."""
    fs_caps.require(fs_caps.offline_attribute_skip_reason(tmp_path))
    root = build(tmp_path / "repo", {"cloud.txt": "x", "local.txt": "y"})
    assert fs_caps.set_file_attributes(root / "cloud.txt", fs_caps.FILE_ATTRIBUTE_OFFLINE)
    try:
        inventory = run(root)
    finally:
        fs_caps.set_file_attributes(root / "cloud.txt", fs_caps.FILE_ATTRIBUTE_NORMAL)
    assert inventory.entry(RelPath(("cloud.txt",))).kind is EntryKind.OFFLINE
    assert skips(inventory) == [("cloud.txt", "offline_file", None)]
    assert inventory.incomplete_reasons == (SkipReason.OFFLINE_FILE,)
    assert incomplete(inventory) == []  # the listing itself is complete
    assert [entry.path.display() for entry in inventory.readable_files()] == ["local.txt"]


@pytest.mark.trace("T-SCN-011")
@pytest.mark.parametrize(
    "attribute",
    [FILE_ATTRIBUTE_OFFLINE, FILE_ATTRIBUTE_RECALL_ON_OPEN, FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS],
)
@pytest.mark.parametrize("is_directory", [False, True])
def test_offline_and_recall_attributes_simulated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, attribute: int, is_directory: bool
) -> None:
    force_path_mode(monkeypatch)
    root = build(tmp_path / "repo", {"entry": {"x.txt": "x"} if is_directory else "x"})
    patch = LstatPatch().on(
        root.resolve() / "entry",
        lambda real: fake_status(real, st_file_attributes=attribute),
    )
    monkeypatch.setattr(os, "lstat", patch)
    listed = ScandirPatch()
    monkeypatch.setattr(os, "scandir", listed)
    inventory = run(root)
    assert inventory.entry(RelPath(("entry",))).kind is EntryKind.OFFLINE
    assert skips(inventory) == [("entry", "offline_file", None)]
    assert incomplete(inventory) == (["entry"] if is_directory else [])
    assert listed.yielded == 1  # only the root was listed


# --- Names (T-SCN-013) ----------------------------------------------------------------------------


@pytest.mark.trace("T-SCN-013")
def test_nfc_name_collision_is_a_gap_real(tmp_path: Path) -> None:
    fs_caps.require(fs_caps.name_skip_reason(tmp_path, "é.txt"))
    root = build(tmp_path / "repo", {"é.txt": "nfc", "é.txt": "nfd"})
    if len(os.listdir(root)) != 2:
        pytest.skip("the file system normalizes names, so the collision cannot exist")
    inventory = run(root)
    assert paths(inventory) == ["é.txt"]
    assert inventory.entries[0].raw_name == "é.txt"  # first by raw code point order
    assert skips(inventory) == [("é.txt", "name_collision", None)]
    assert incomplete(inventory) == ["."]


@pytest.mark.trace("T-SCN-013")
@pytest.mark.parametrize(
    ("name", "display"),
    [
        ("evil‮txt.exe", "evil\\u202Etxt.exe"),
        ("bad\udc80.txt", "bad\\x80.txt"),
        ("zero​width", "zero\\u200Bwidth"),
        ("-dash and space", "-dash and space"),
        ("日本語.md", "日本語.md"),
    ],
)
def test_unusual_names_are_recorded_and_escaped_for_display(
    tmp_path: Path, name: str, display: str
) -> None:
    fs_caps.require(fs_caps.name_skip_reason(tmp_path, name))
    root = build(tmp_path / "repo", {name: b"x"})
    inventory = run(root)
    assert paths(inventory) == [display]
    assert inventory.entries[0].raw_name == name
    assert inventory.complete


@pytest.mark.trace("T-SCN-013")
def test_case_variants_follow_file_system_case_sensitivity(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", {"README": "upper"})
    (root / "readme").write_text("lower", encoding="utf-8")
    inventory = run(root)
    if fs_caps.case_sensitive(tmp_path):
        assert paths(inventory) == ["README", "readme"]
    else:
        assert paths(inventory) == ["README"]


# --- Root given as a link (T-LNK-007) -------------------------------------------------------------


@pytest.mark.trace("T-LNK-007")
def test_root_given_as_junction_is_accepted_and_inner_links_not_followed(tmp_path: Path) -> None:
    fs_caps.require(fs_caps.junction_skip_reason(tmp_path))
    real_root = build(tmp_path / "real", {"a.txt": "x"})
    outside = build(tmp_path / "outside", {"o.txt": "x"})
    fs_caps.make_junction(real_root / "inner", outside)
    fs_caps.make_junction(tmp_path / "alias", real_root)
    inventory = run(tmp_path / "alias")
    assert inventory.root.name == "real"
    assert paths(inventory) == ["a.txt", "inner"]
    assert inventory.entry(RelPath(("inner",))).kind is EntryKind.LINK
    os.rmdir(tmp_path / "alias")
    os.rmdir(real_root / "inner")
    shutil.rmtree(outside)
