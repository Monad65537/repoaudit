"""Safe reading, budgets, classification and change detection.

Covers T-RD-001 to T-RD-006, T-RD-009, T-RD-011 to T-RD-016 and T-LNK-006. Tests marked
"simulated" use fault injection; all others use real files.
"""

import copy
import errno
import json
import os
import pickle
import stat
from pathlib import Path

import pytest

from helpers import fs_caps
from helpers.fault_injection import force_path_mode, same_path
from helpers.repo_builder import build
from helpers.secrets_factory import aws_access_key_id, sentinel
from repoaudit.limits import ScanLimits
from repoaudit.models import Classification, DiagnosticCode, Inventory
from repoaudit.paths import RelPath, validate_root
from repoaudit.reader import FileReader
from repoaudit.scanner import scan

SMALL = {"max_file_bytes": 64, "max_total_read_bytes": 1_000, "binary_sniff_bytes": 16}


def setup(root: Path, **limits: int) -> tuple[Inventory, FileReader]:
    chosen = ScanLimits(**{**SMALL, **limits})
    inventory = scan(validate_root(str(root)), chosen)
    return inventory, FileReader(inventory, chosen)


def p(*parts: str) -> RelPath:
    return RelPath(parts)


def outcome(result) -> tuple:
    return (
        result.classification.value,
        result.encoding.value if result.encoding else None,
        result.skip_reason.value if result.skip_reason else None,
        result.bytes_read,
    )


# --- Oversized files (T-RD-001) ---------------------------------------------------------------


@pytest.mark.trace("T-RD-001")
@pytest.mark.parametrize(
    ("size", "expected"),
    [
        (63, ("text", "utf-8", None, 63)),
        (64, ("text", "utf-8", None, 64)),  # exactly max_file_bytes is read
        (65, ("unread", None, "file_too_large", 16)),  # only the sniff prefix is read
    ],
)
def test_max_file_bytes_boundary_for_text(tmp_path: Path, size: int, expected: tuple) -> None:
    root = build(tmp_path / "repo", {"f.txt": b"a" * size})
    _, reader = setup(root)
    result = reader.read(p("f.txt"))
    assert outcome(result) == expected
    assert reader.statistics.bytes_read == expected[3]


@pytest.mark.trace("T-RD-001")
def test_oversized_binary_is_a_policy_skip(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", {"blob.bin": b"\x00" + b"b" * 99})
    inventory, reader = setup(root)
    result = reader.read(p("blob.bin"))
    assert outcome(result) == ("binary", None, "oversized_binary", 16)
    assert not result.skip_reason.is_gap
    assert result.content is None
    assert reader.statistics.binary_files == 1
    assert reader.statistics.files_read == 0
    assert inventory.complete


# --- Read budget (T-RD-002, T-RD-016) ----------------------------------------------------------


@pytest.mark.trace("T-RD-002", "T-RD-016")
@pytest.mark.parametrize(
    ("budget", "read_files"),
    [(31, ["a", "b", "c"]), (30, ["a", "b", "c"]), (29, ["a", "b"]), (20, ["a", "b"]), (19, ["a"])],
)
def test_budget_boundaries_and_exhaustion(
    tmp_path: Path, budget: int, read_files: list[str]
) -> None:
    root = build(tmp_path / "repo", {"a": b"1" * 10, "b": b"2" * 10, "c": b"3" * 10, "d": b""})
    inventory, reader = setup(
        root, max_total_read_bytes=budget, max_file_bytes=10, binary_sniff_bytes=4
    )
    results = {entry.path.name: reader.read(entry.path) for entry in inventory.readable_files()}
    assert [name for name, result in results.items() if result.fully_read] == (
        read_files + (["d"] if len(read_files) == 3 else [])
    )
    for result in results.values():
        if not result.fully_read:
            # Every later file is refused, including the empty one.
            assert outcome(result) == ("unread", None, "read_budget_exhausted", 0)
            assert result.skip.reason.is_gap
    assert reader.statistics.bytes_read == 10 * len(read_files)
    assert reader.statistics.bytes_read <= budget


@pytest.mark.trace("T-RD-002")
def test_budget_outcome_is_deterministic(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", {f"f{index}": b"x" * index for index in range(10)})

    def run() -> list[tuple]:
        inventory, reader = setup(
            root, max_total_read_bytes=20, max_file_bytes=10, binary_sniff_bytes=4
        )
        return [outcome(reader.read(entry.path)) for entry in inventory.readable_files()]

    first = run()
    assert first == run()
    assert [item[2] for item in first] == [None] * 6 + ["read_budget_exhausted"] * 4


@pytest.mark.trace("T-RD-016")
def test_budget_refusal_happens_before_opening(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = build(tmp_path / "repo", {"a": b"x" * 25, "b": b"y" * 25})
    _, reader = setup(root, max_total_read_bytes=40, max_file_bytes=30)
    assert outcome(reader.read(p("a"))) == ("text", "utf-8", None, 25)
    opened: list[object] = []
    real_open = os.open
    monkeypatch.setattr(
        os, "open", lambda path, *a, **k: opened.append(path) or real_open(path, *a, **k)
    )
    assert outcome(reader.read(p("b"))) == ("unread", None, "read_budget_exhausted", 0)
    assert opened == []


@pytest.mark.trace("T-RD-016")
def test_oversized_sniff_consumes_the_budget(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", {"a-big.txt": b"x" * 100, "b.txt": b"y" * 10})
    _, reader = setup(root, max_total_read_bytes=25, max_file_bytes=20, binary_sniff_bytes=16)
    assert outcome(reader.read(p("a-big.txt"))) == ("unread", None, "file_too_large", 16)
    assert outcome(reader.read(p("b.txt"))) == ("unread", None, "read_budget_exhausted", 0)
    assert reader.statistics.bytes_read == 16


@pytest.mark.trace("T-RD-016", "T-RD-012")
def test_bytes_of_rejected_reads_are_counted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real growth at a fixed point: data is appended right after the open-time fstat."""
    force_path_mode(monkeypatch)
    root = build(tmp_path / "repo", {"grows.txt": b"x" * 10})
    _, reader = setup(root)
    real_fstat = os.fstat
    calls: list[int] = []

    def growing_fstat(descriptor: int) -> os.stat_result:
        status = real_fstat(descriptor)
        calls.append(descriptor)
        if len(calls) == 1:
            with open(root / "grows.txt", "ab") as handle:
                handle.write(b"y" * 20)
        return status

    monkeypatch.setattr(os, "fstat", growing_fstat)
    result = reader.read(p("grows.txt"))
    assert outcome(result) == ("unread", None, "changed_during_scan", 11)  # size + probe byte
    assert reader.statistics.bytes_read == 11
    assert result.content is None


# --- Classification and decoding (T-RD-003, T-RD-004, T-RD-005, T-RD-009, T-RD-011) -------------


@pytest.mark.trace("T-RD-003")
@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (b"abc\x00def", ("binary", None, None, 7)),
        (b"\x00", ("binary", None, None, 1)),
        (b"\xff\xfeA\x00B\x00", ("text", "utf-16", None, 6)),  # UTF-16 LE BOM with NUL bytes
        (b"\xfe\xff\x00A\x00B", ("text", "utf-16", None, 6)),
        (b"A\x00B\x00", ("binary", None, None, 4)),  # UTF-16 without BOM is binary
        (b"\x89PNG\r\n\x1a\n\x00\x00", ("binary", None, None, 10)),
    ],
)
def test_binary_detection(tmp_path: Path, data: bytes, expected: tuple) -> None:
    root = build(tmp_path / "repo", {"f": data})
    _, reader = setup(root)
    result = reader.read(p("f"))
    assert outcome(result) == expected
    if expected[0] == "binary":
        assert result.content is None
        assert reader.statistics.binary_files == 1


@pytest.mark.trace("T-RD-011")
@pytest.mark.parametrize(("position", "binary"), [(14, True), (15, True), (16, False), (17, False)])
def test_sniff_prefix_boundary(tmp_path: Path, position: int, binary: bool) -> None:
    data = bytearray(b"a" * 30)
    data[position] = 0
    root = build(tmp_path / "repo", {"f": bytes(data)})
    _, reader = setup(root)  # binary_sniff_bytes = 16: positions 0..15 are inspected
    result = reader.read(p("f"))
    assert result.classification is (Classification.BINARY if binary else Classification.TEXT)


@pytest.mark.trace("T-RD-004")
@pytest.mark.parametrize(
    ("data", "encoding", "text"),
    [
        ("café\n".encode(), "utf-8", "café\n"),
        (b"\xef\xbb\xbfhello\n", "utf-8-sig", "hello\n"),
        ("﻿hi\n".encode("utf-16-le"), "utf-16", "hi\n"),
        ("﻿hi\n".encode("utf-16-be"), "utf-16", "hi\n"),
    ],
)
def test_supported_encodings(tmp_path: Path, data: bytes, encoding: str, text: str) -> None:
    root = build(tmp_path / "repo", {"f": data})
    _, reader = setup(root)
    result = reader.read(p("f"))
    assert result.encoding.value == encoding
    assert result.content.text() == text
    assert result.content.raw() == data
    assert result.diagnostic is None


@pytest.mark.trace("T-RD-004")
@pytest.mark.parametrize(
    "data",
    [
        b"caf\xe9\n",  # Latin-1
        b"\xc3\x28",  # invalid UTF-8 sequence
        b"\xef\xbb\xbf\xff",  # UTF-8 BOM followed by an invalid byte
        b"\xff\xfeA",  # UTF-16 BOM with an odd number of bytes
        b"\xed\xa0\x80",  # encoded surrogate
    ],
)
def test_unsupported_encoding_is_a_diagnostic_not_a_gap(tmp_path: Path, data: bytes) -> None:
    root = build(tmp_path / "repo", {"f": data})
    _, reader = setup(root)
    result = reader.read(p("f"))
    assert outcome(result) == ("text", "unsupported", None, len(data))
    assert result.diagnostic.code is DiagnosticCode.UNSUPPORTED_ENCODING
    assert result.skip is None
    assert result.content.raw() == data
    with pytest.raises(ValueError, match="supported text encoding"):
        result.content.text()


@pytest.mark.trace("T-RD-005")
def test_empty_file(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", {"empty": b""})
    _, reader = setup(root)
    result = reader.read(p("empty"))
    assert outcome(result) == ("text", "utf-8", None, 0)
    assert result.line_count == 0
    assert result.content.text() == ""


@pytest.mark.trace("T-RD-009")
@pytest.mark.parametrize(
    ("data", "lines"),
    [
        (b"a\nb\nc\n", 3),
        (b"a\r\nb\r\nc\r\n", 3),
        (b"a\nb\nc", 3),
        (b"a\r\nb\r\nc", 3),
        (b"\n", 1),
        (b"x", 1),
        (b"\xef\xbb\xbf", 1),
        ("a\nb".encode("utf-16"), 2),
        ("a\r\nb\r\n".encode("utf-16"), 2),
        (b"caf\xe9\nx", 2),  # unsupported encoding: counted on raw bytes
    ],
)
def test_line_counts(tmp_path: Path, data: bytes, lines: int) -> None:
    root = build(tmp_path / "repo", {"f": data})
    _, reader = setup(root)
    assert reader.read(p("f")).line_count == lines


# --- Errors (T-RD-006) -------------------------------------------------------------------------


@pytest.mark.trace("T-RD-006")
@pytest.mark.parametrize(
    ("error", "reason", "detail"),
    [
        (PermissionError(errno.EACCES, "Odmowa dostępu"), "permission_denied", "EACCES"),
        (OSError(errno.EIO, "Błąd"), "io_error", "EIO"),
        (OSError(errno.ELOOP, "too many links"), "changed_during_scan", "ELOOP"),
        (FileNotFoundError(errno.ENOENT, "gone"), "changed_during_scan", "ENOENT"),
    ],
)
def test_open_errors_simulated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: OSError, reason: str, detail: str
) -> None:
    force_path_mode(monkeypatch)
    root = build(tmp_path / "repo", {"f.txt": "x"})
    _, reader = setup(root)

    def failing_open(path: object, *args: object, **kwargs: object) -> int:
        raise error

    monkeypatch.setattr(os, "open", failing_open)
    result = reader.read(p("f.txt"))
    assert outcome(result) == ("unread", None, reason, 0)
    assert result.skip_detail == detail
    assert "Odmowa" not in repr(result)


@pytest.mark.trace("T-RD-006")
def test_read_error_after_partial_read_counts_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulated: the second read call fails with EIO."""
    root = build(tmp_path / "repo", {"f.txt": b"x" * 40})
    _, reader = setup(root)
    real_read = os.read
    calls: list[int] = []

    def flaky_read(descriptor: int, count: int) -> bytes:
        calls.append(count)
        if len(calls) == 2:
            raise OSError(errno.EIO, "device error")
        return real_read(descriptor, min(count, 25))

    monkeypatch.setattr(os, "read", flaky_read)
    result = reader.read(p("f.txt"))
    assert outcome(result) == ("unread", None, "io_error", 25)
    assert result.skip_detail == "EIO"
    assert reader.statistics.bytes_read == 25


@pytest.mark.trace("T-RD-006")
def test_permission_denied_real_chmod(tmp_path: Path) -> None:
    fs_caps.require(fs_caps.permission_denial_skip_reason(tmp_path))
    root = build(tmp_path / "repo", {"f.txt": "x"})
    _, reader = setup(root)
    os.chmod(root / "f.txt", 0)
    try:
        result = reader.read(p("f.txt"))
    finally:
        os.chmod(root / "f.txt", stat.S_IRUSR | stat.S_IWUSR)
    assert outcome(result) == ("unread", None, "permission_denied", 0)


# --- Changes between traversal and read (T-LNK-006, T-RD-012, T-RD-015) -------------------------


@pytest.mark.trace("T-LNK-006")
def test_file_removed_after_scan(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", {"f.txt": "x"})
    _, reader = setup(root)
    (root / "f.txt").unlink()
    result = reader.read(p("f.txt"))
    assert outcome(result) == ("unread", None, "changed_during_scan", 0)
    assert result.skip_detail == "ENOENT"


@pytest.mark.trace("T-LNK-006")
def test_file_replaced_with_same_size_and_time(tmp_path: Path) -> None:
    """Real: only the identity differs, because size and modification time are restored."""
    root = build(tmp_path / "repo", {"f.txt": b"original"})
    _, reader = setup(root)
    status = os.lstat(root / "f.txt")
    os.rename(root / "f.txt", tmp_path / "old.txt")
    (root / "f.txt").write_bytes(b"replaced")
    os.utime(root / "f.txt", ns=(status.st_atime_ns, status.st_mtime_ns))
    assert os.lstat(root / "f.txt").st_ino != status.st_ino
    result = reader.read(p("f.txt"))
    assert outcome(result) == ("unread", None, "changed_during_scan", 0)


@pytest.mark.trace("T-LNK-006")
def test_file_replaced_by_directory(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", {"f.txt": "x"})
    _, reader = setup(root)
    (root / "f.txt").unlink()
    (root / "f.txt").mkdir()
    assert outcome(reader.read(p("f.txt"))) == ("unread", None, "changed_during_scan", 0)


@pytest.mark.trace("T-LNK-006", "T-SAF-006")
def test_file_replaced_by_junction_to_external_data(tmp_path: Path) -> None:
    fs_caps.require(fs_caps.junction_skip_reason(tmp_path))
    outside = build(tmp_path / "outside", {"f.txt": sentinel("junction-swap")})
    root = build(tmp_path / "repo", {"f.txt": "x"})
    _, reader = setup(root)
    (root / "f.txt").unlink()
    fs_caps.make_junction(root / "f.txt", outside)
    result = reader.read(p("f.txt"))
    assert outcome(result) == ("unread", None, "changed_during_scan", 0)


@pytest.mark.trace("T-LNK-006")
def test_file_replaced_by_symlink(tmp_path: Path) -> None:
    fs_caps.require(fs_caps.symlink_skip_reason(tmp_path))
    outside = build(tmp_path / "outside", {"loot.txt": sentinel("symlink-swap")})
    root = build(tmp_path / "repo", {"f.txt": "x"})
    _, reader = setup(root)
    (root / "f.txt").unlink()
    fs_caps.make_symlink(root / "f.txt", outside / "loot.txt")
    assert outcome(reader.read(p("f.txt"))) == ("unread", None, "changed_during_scan", 0)


@pytest.mark.trace("T-RD-012")
@pytest.mark.parametrize("change", ["append", "rewrite_same_size", "truncate"])
def test_modification_after_scan_is_detected(tmp_path: Path, change: str) -> None:
    root = build(tmp_path / "repo", {"f.txt": b"0123456789"})
    _, reader = setup(root)
    status = os.lstat(root / "f.txt")
    target = root / "f.txt"
    if change == "append":
        with open(target, "ab") as handle:
            handle.write(b"+")
    elif change == "rewrite_same_size":
        with open(target, "r+b") as handle:
            handle.write(b"X")
        os.utime(target, ns=(status.st_atime_ns, status.st_mtime_ns + 1_000_000_000))
    else:
        with open(target, "r+b") as handle:
            handle.truncate(5)
    assert outcome(reader.read(p("f.txt"))) == ("unread", None, "changed_during_scan", 0)


@pytest.mark.trace("T-RD-012")
def test_truncation_during_read_is_detected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real truncation at a fixed point: right after the open-time fstat."""
    force_path_mode(monkeypatch)
    root = build(tmp_path / "repo", {"f.txt": b"x" * 30})
    _, reader = setup(root)
    real_fstat = os.fstat
    calls: list[int] = []

    def truncating_fstat(descriptor: int) -> os.stat_result:
        status = real_fstat(descriptor)
        calls.append(descriptor)
        if len(calls) == 1:
            with open(root / "f.txt", "r+b") as handle:
                handle.truncate(10)
        return status

    monkeypatch.setattr(os, "fstat", truncating_fstat)
    result = reader.read(p("f.txt"))
    assert outcome(result) == ("unread", None, "changed_during_scan", 10)


@pytest.mark.trace("T-RD-012")
def test_descriptor_identity_mismatch_is_detected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulated: the opened descriptor reports another identity (a swap between the
    pre-open lstat and the open). No byte is read."""
    force_path_mode(monkeypatch)
    root = build(tmp_path / "repo", {"f.txt": b"x" * 10})
    _, reader = setup(root)
    real_fstat = os.fstat
    reads: list[int] = []
    real_read = os.read

    class Other:
        def __init__(self, real: os.stat_result) -> None:
            self.__dict__.update(
                {name: getattr(real, name) for name in dir(real) if name.startswith("st_")}
            )
            self.st_ino = real.st_ino + 1

    monkeypatch.setattr(os, "fstat", lambda descriptor: Other(real_fstat(descriptor)))
    monkeypatch.setattr(
        os, "read", lambda descriptor, count: reads.append(count) or real_read(descriptor, count)
    )
    assert outcome(reader.read(p("f.txt"))) == ("unread", None, "changed_during_scan", 0)
    assert reads == []


@pytest.mark.trace("T-RD-015")
def test_offline_attribute_set_after_scan(tmp_path: Path) -> None:
    fs_caps.require(fs_caps.offline_attribute_skip_reason(tmp_path))
    root = build(tmp_path / "repo", {"f.txt": "x"})
    _, reader = setup(root)
    assert fs_caps.set_file_attributes(root / "f.txt", fs_caps.FILE_ATTRIBUTE_OFFLINE)
    try:
        result = reader.read(p("f.txt"))
    finally:
        fs_caps.set_file_attributes(root / "f.txt", fs_caps.FILE_ATTRIBUTE_NORMAL)
    assert outcome(result) == ("unread", None, "offline_file", 0)
    assert result.skip.reason.is_gap


@pytest.mark.trace("T-RD-015", "T-SAF-006")
def test_parent_replaced_by_junction(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fs_caps.require(fs_caps.junction_skip_reason(tmp_path))
    outside = build(tmp_path / "outside", {"f.txt": sentinel("parent-swap")})
    root = build(tmp_path / "repo", {"dir": {"f.txt": "x"}})
    _, reader = setup(root)
    os.rename(root / "dir", tmp_path / "dir-moved")
    fs_caps.make_junction(root / "dir", outside)
    opened: list[object] = []
    real_open = os.open
    monkeypatch.setattr(
        os, "open", lambda path, *a, **k: opened.append(path) or real_open(path, *a, **k)
    )
    result = reader.read(p("dir", "f.txt"))
    assert outcome(result) == ("unread", None, "changed_during_scan", 0)
    assert opened == []  # the ancestor check refuses before anything is opened


@pytest.mark.trace("T-RD-015")
def test_parent_replaced_by_another_directory(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", {"dir": {"f.txt": "x"}, "twin": {"f.txt": "x"}})
    _, reader = setup(root)
    os.rename(root / "dir", tmp_path / "dir-moved")
    os.rename(root / "twin", root / "dir")
    assert outcome(reader.read(p("dir", "f.txt"))) == ("unread", None, "changed_during_scan", 0)


@pytest.mark.trace("T-RD-015")
def test_root_replaced_after_scan(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", {"f.txt": "x"})
    _, reader = setup(root)
    os.rename(root, tmp_path / "repo-old")
    build(tmp_path / "repo", {"f.txt": "x"})
    assert outcome(reader.read(p("f.txt"))) == ("unread", None, "changed_during_scan", 0)


# --- Eligibility (T-RD-014) ----------------------------------------------------------------------


@pytest.mark.trace("T-RD-014")
def test_each_file_is_read_at_most_once(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", {"f.txt": "x"})
    _, reader = setup(root)
    reader.read(p("f.txt"))
    with pytest.raises(ValueError, match="already been read"):
        reader.read(p("f.txt"))
    assert reader.statistics.bytes_read == 1


@pytest.mark.trace("T-RD-014")
def test_ineligible_entries_are_rejected(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", {"dir": {"node_modules": {"m.js": "x"}}, ".git": "gitdir: x"})
    _, reader = setup(root)
    for path in (p("dir"), p("missing"), p(".git"), p("dir", "node_modules", "m.js")):
        with pytest.raises(ValueError, match="not a readable regular file"):
            reader.read(path)
    with pytest.raises(TypeError):
        reader.read("dir")  # type: ignore[arg-type]
    assert reader.statistics.bytes_read == 0


@pytest.mark.trace("T-RD-014")
def test_reader_requires_an_inventory() -> None:
    with pytest.raises(TypeError):
        FileReader("inventory")  # type: ignore[arg-type]


# --- Content opacity and retention bound (T-RD-013) ----------------------------------------------


@pytest.mark.trace("T-RD-013")
def test_content_is_not_exposed_by_representations_or_serialization(tmp_path: Path) -> None:
    secret = aws_access_key_id()
    root = build(tmp_path / "repo", {"config.ini": f"key = {secret}\n"})
    inventory, reader = setup(root)
    result = reader.read(p("config.ini"))
    assert secret in result.content.text()  # retained for later analysis
    for text in (
        repr(result),
        str(result),
        repr(result.content),
        str(result.content),
        f"{result.content}",
        repr(inventory),
    ):
        assert secret not in text
    with pytest.raises(TypeError) as caught:
        pickle.dumps(result.content)
    assert secret not in str(caught.value)
    with pytest.raises(TypeError):
        copy.deepcopy(result)
    with pytest.raises(TypeError) as caught:
        json.dumps(result.content)
    assert secret not in str(caught.value)
    with pytest.raises(AttributeError):
        result.content._data = b""  # type: ignore[misc]


@pytest.mark.trace("T-RD-013")
def test_retained_content_is_bounded_by_the_budget(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", {f"f{index:02}": b"z" * 60 for index in range(40)})
    inventory, reader = setup(root, max_total_read_bytes=500)
    retained = 0
    for entry in inventory.readable_files():
        result = reader.read(entry.path)
        if result.content is not None:
            retained += result.content.size
    assert retained == 480  # eight whole files of 60 bytes
    assert retained <= reader.statistics.bytes_read <= 500


@pytest.mark.trace("T-RD-013")
def test_error_messages_contain_no_content(tmp_path: Path) -> None:
    secret = aws_access_key_id()
    root = build(tmp_path / "repo", {"a.txt": secret})
    _, reader = setup(root)
    reader.read(p("a.txt"))
    with pytest.raises(ValueError, match="already been read") as caught:
        reader.read(p("a.txt"))
    assert secret not in str(caught.value)
    assert same_path(root, root)  # helper sanity
