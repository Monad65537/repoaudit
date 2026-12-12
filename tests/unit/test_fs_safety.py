"""Cross-cutting file-system safety invariants (T-SAF-005, T-SAF-006, T-SAF-007).

These tests exercise finite, synthetic trees. Passing them does not prove isolation on
every file system; see SPECIFICATION.md Section 12 for the residual risks.
"""

import ast
import builtins
import io
import os
from pathlib import Path

import pytest

from helpers import fs_caps
from helpers.doc_tables import REPO_ROOT
from helpers.repo_builder import build, snapshot
from helpers.secrets_factory import aws_access_key_id, private_key_block, sentinel
from repoaudit.limits import ScanLimits
from repoaudit.paths import validate_root
from repoaudit.reader import FileReader
from repoaudit.scanner import scan

SOURCE = REPO_ROOT / "src" / "repoaudit"


def sample_tree(base: Path) -> Path:
    return build(
        base / "repo",
        {
            "README.md": "# Example\n",
            "config.env": f"KEY={aws_access_key_id()}\n",
            "id_rsa": private_key_block(),
            "data.bin": b"\x00\x01\x02" * 10,
            "latin1.txt": b"caf\xe9",
            "src": {"pkg": {"mod.py": "x = 1\n", "__pycache__": {"mod.pyc": b"\x00"}}},
            "node_modules": {"dep": {"index.js": "module.exports = 1\n"}},
            ".git": {"HEAD": "ref: refs/heads/main\n", "hooks": {"pre-commit": "exit 1\n"}},
            "big.txt": b"y" * 5_000,
        },
    )


def read_everything(root: Path, limits: ScanLimits | None = None) -> tuple[object, list]:
    chosen = limits or ScanLimits()
    inventory = scan(validate_root(str(root)), chosen)
    reader = FileReader(inventory, chosen)
    return inventory, [reader.read(entry.path) for entry in inventory.readable_files()]


# --- T-SAF-005: only the reader opens files ------------------------------------------------------


DIRECTORY_FLAG = getattr(os, "O_DIRECTORY", 0)


def is_directory_open(flags: int) -> bool:
    return bool(DIRECTORY_FLAG) and flags & DIRECTORY_FLAG == DIRECTORY_FLAG


@pytest.mark.trace("T-SAF-005")
def test_scanner_never_opens_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Real tree. The scanner may open directories (descriptor mode, O_DIRECTORY) only."""
    root = sample_tree(tmp_path)
    validated = validate_root(str(root))
    real_open = os.open

    def forbidden(*args: object, **kwargs: object) -> object:
        raise AssertionError("the scanner opened a file")

    def directories_only(path: object, flags: int, *args: object, **kwargs: object) -> int:
        if not is_directory_open(flags):
            raise AssertionError("the scanner opened something other than a directory")
        return real_open(path, flags, *args, **kwargs)  # type: ignore[arg-type]

    for owner, name in ((builtins, "open"), (io, "open"), (os, "read")):
        monkeypatch.setattr(owner, name, forbidden)
    monkeypatch.setattr(os, "open", directories_only)
    inventory = scan(validated)
    assert inventory.statistics.files_seen == 7  # six at the root and src/pkg/mod.py


@pytest.mark.trace("T-SAF-005")
def test_reader_opens_each_read_file_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = sample_tree(tmp_path)
    inventory = scan(validate_root(str(root)))
    reader = FileReader(inventory)
    opened: list[tuple[str, bool]] = []
    real_open = os.open

    def recording(path: object, flags: int, *args: object, **kwargs: object) -> int:
        if not is_directory_open(flags):
            opened.append((os.fspath(path), "dir_fd" in kwargs))  # type: ignore[arg-type]
        return real_open(path, flags, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(os, "open", recording)
    monkeypatch.setattr(builtins, "open", lambda *a, **k: pytest.fail("builtins.open used"))
    results = [reader.read(entry.path) for entry in inventory.readable_files()]
    assert len(opened) == len(results) == 7  # excluded directories are not read
    for path, relative in opened:
        if relative:  # descriptor mode: one name relative to a verified parent descriptor
            assert os.sep not in path
            assert path not in (".", "..")
        else:  # path mode: an absolute path inside the root
            assert Path(path).is_relative_to(root.resolve())
    assert len({path for path, relative in opened if not relative}) == sum(
        not relative for _, relative in opened
    )  # no repeats


def _calls(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Call):
            function = node.func
            if isinstance(function, ast.Name):
                names.add(function.id)
            elif isinstance(function, ast.Attribute):
                owner = function.value.id if isinstance(function.value, ast.Name) else "?"
                names.add(f"{owner}.{function.attr}")
    return names


def _open_calls(path: Path) -> list[ast.expr]:
    """The flags argument of every ``os.open`` call in ``path``."""
    return [
        node.args[1]
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and (node.func.value.id, node.func.attr) == ("os", "open")
    ]


@pytest.mark.trace("T-SAF-005")
def test_only_the_reader_module_reads_content() -> None:
    content_calls = {"open", "os.read", "io.open", "?.read_bytes", "?.read_text"}
    users = {
        path.relative_to(SOURCE).as_posix()
        for path in sorted(SOURCE.rglob("*.py"))
        if _calls(path) & content_calls
    }
    assert users == {"reader.py"}
    opened = {
        path.relative_to(SOURCE).as_posix()
        for path in sorted(SOURCE.rglob("*.py"))
        if _calls(path) & {"os.open", "os.write", "os.replace", "os.unlink", "?.write_bytes"}
    }
    assert opened == {"reader.py", "report_output.py", "scanner.py"}
    # The scanner opens only directories: every os.open call passes directory_flags().
    scanner_opens = _open_calls(SOURCE / "scanner.py")
    assert scanner_opens
    assert all(
        isinstance(flags, ast.Call)
        and isinstance(flags.func, ast.Name)
        and flags.func.id == "directory_flags"
        for flags in scanner_opens
    )
    assert not _calls(SOURCE / "scanner.py") & {"os.write", "os.replace", "os.unlink"}
    filesystem_calls = {"os.scandir", "os.lstat", "os.stat", "os.fstat", "os.listdir", "os.walk"}
    metadata_users = {
        path.relative_to(SOURCE).as_posix()
        for path in sorted(SOURCE.rglob("*.py"))
        if _calls(path) & filesystem_calls
    }
    assert metadata_users == {"paths.py", "reader.py", "scanner.py", "report_output.py"}


# --- T-SAF-006: content outside the root is never returned ----------------------------------------


@pytest.mark.trace("T-SAF-006")
def test_external_sentinel_is_never_returned(tmp_path: Path) -> None:
    fs_caps.require(fs_caps.junction_skip_reason(tmp_path))
    marker = sentinel("external")
    outside = build(tmp_path / "outside", {"loot.txt": marker, "nested": {"more.txt": marker}})
    root = build(tmp_path / "repo", {"own.txt": "x", "sub": {}})
    fs_caps.make_junction(root / "ext", outside)
    fs_caps.make_junction(root / "sub" / "deeper", outside / "nested")
    fs_caps.make_junction(root / "sub" / "loop", root)
    inventory, results = read_everything(root)
    assert [entry.path.display() for entry in inventory.entries] == [
        "ext", "own.txt", "sub", "sub/deeper", "sub/loop",
    ]  # fmt: skip
    for result in results:
        assert result.content is None or marker not in result.content.raw()


# --- T-SAF-007: the scanned tree is unchanged -----------------------------------------------------


@pytest.mark.trace("T-SAF-007")
def test_scan_and_read_leave_the_tree_unchanged(tmp_path: Path) -> None:
    root = sample_tree(tmp_path)
    if fs_caps.junction_skip_reason(tmp_path) is None:
        fs_caps.make_junction(root / "ext", build(tmp_path / "outside", {"o.txt": "o"}))
    before = snapshot(root)
    outside_before = snapshot(tmp_path / "outside") if (tmp_path / "outside").exists() else None
    read_everything(root)
    read_everything(
        root, ScanLimits(max_total_read_bytes=100, max_file_bytes=100, binary_sniff_bytes=8)
    )
    assert snapshot(root) == before
    if outside_before is not None:
        assert snapshot(tmp_path / "outside") == outside_before


@pytest.mark.trace("T-SAF-007", "T-SCN-001")
def test_identical_trees_give_identical_ordered_results(tmp_path: Path) -> None:
    root = sample_tree(tmp_path)

    def summary() -> list[tuple]:
        inventory, results = read_everything(
            root, ScanLimits(max_total_read_bytes=200, max_file_bytes=100, binary_sniff_bytes=8)
        )
        return [
            (entry.path, entry.kind, entry.size) for entry in inventory.entries
        ] + [
            (
                r.path, r.classification, r.encoding, r.skip_reason, r.bytes_read,
                r.content.raw() if r.content else None,
            )
            for r in results
        ]  # fmt: skip

    assert summary() == summary()
