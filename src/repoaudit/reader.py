"""Bounded, link-safe reads of inventoried files (SPECIFICATION.md Sections 5.4 to 5.6).

Guarantees enforced by this module:

- Only regular files recorded in the inventory are opened, each at most once, read-only.
- Before any byte is read, the opened descriptor must be a regular file with the identity,
  size and modification time recorded during traversal.
- Every read is bounded by the per-file limit and the remaining total budget, regardless of
  the size reported by the file system, and every byte taken from a file is counted.

Descriptor-relative mode (POSIX, RG-1): the root is opened as a directory descriptor and
verified, each ancestor is opened relative to its parent with ``O_DIRECTORY | O_NOFOLLOW``
and verified by ``fstat``, the file is checked with ``fstatat`` (no follow) and opened with
``O_NOFOLLOW | O_NONBLOCK`` relative to its verified parent. No absolute path below the
root is resolved, so a link substituted for any component is refused instead of followed.
At most four descriptors are open at once, and all are closed on every path.

Path-based mode (Windows): ancestors and the file are revalidated with ``lstat`` before
opening, and the descriptor is checked again after reading. These checks detect changes
that persist; they cannot detect a change that is reverted between two checks. See
SPECIFICATION.md Sections 5.4 and 5.11 and Limitations L9 and L14 for the residual risks.
"""

import errno
import os
import stat
from typing import Final

from repoaudit.limits import DEFAULT_LIMITS, ScanLimits
from repoaudit.models import (
    GIT_NAME_KEY,
    Classification,
    Content,
    Encoding,
    Entry,
    EntryKind,
    FileRead,
    Inventory,
    ReadStatistics,
    SkipReason,
)
from repoaudit.paths import RelPath, errno_name, name_key
from repoaudit.scanner import (
    FILE_ATTRIBUTE_REPARSE_POINT,
    Chain,
    classify,
    identity_of,
    mapped_detail,
    mapped_reason,
    open_directory,
    open_root,
    reason_for_error,
    require_supported_platform,
    stat_at,
    verify_directory,
)

_OPEN_FLAGS: Final = (
    os.O_RDONLY
    | getattr(os, "O_BINARY", 0)  # Windows: no newline translation
    | getattr(os, "O_NOINHERIT", 0)  # Windows: not inherited by child processes
    | getattr(os, "O_CLOEXEC", 0)  # POSIX: not inherited by child processes
    | getattr(os, "O_NOFOLLOW", 0)  # POSIX: fail if the final component is a link
    | getattr(os, "O_NONBLOCK", 0)  # POSIX: never block if the file became a FIFO
)
_CHUNK_BYTES: Final = 65_536
_UTF8_BOM: Final = b"\xef\xbb\xbf"
_UTF16_BOMS: Final = (b"\xff\xfe", b"\xfe\xff")


def detect_encoding(data: bytes) -> Encoding:
    """Return the encoding of non-binary ``data`` (Section 5.6). Decoding is strict."""
    if data.startswith(_UTF8_BOM):
        encoding, codec = Encoding.UTF_8_SIG, "utf-8-sig"
    elif data.startswith(_UTF16_BOMS):
        encoding, codec = Encoding.UTF_16, "utf-16"
    else:
        encoding, codec = Encoding.UTF_8, "utf-8"
    try:
        data.decode(codec)
    except UnicodeDecodeError:
        return Encoding.UNSUPPORTED
    return encoding


def is_binary(prefix: bytes) -> bool:
    """A NUL byte in the classification prefix, unless it starts with a UTF-16 BOM."""
    return b"\x00" in prefix and not prefix.startswith(_UTF16_BOMS)


def count_lines(data: bytes, encoding: Encoding) -> int:
    """Count ``\\n`` bytes, plus one for a non-empty last line without a newline.

    UTF-16 content is counted on its UTF-8 form; other content on the bytes as read.
    """
    if encoding is Encoding.UTF_16:
        data = data.decode("utf-16").encode("utf-8")
    return data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)


class FileReader:
    """Reads files of one inventory under one read budget.

    The caller chooses the order of reads. Once a file is refused because the remaining
    budget is too small, every later file is refused as well (Section 5.5), so the outcome
    depends only on the order of requests, never on timing.
    """

    def __init__(self, inventory: Inventory, limits: ScanLimits = DEFAULT_LIMITS) -> None:
        if not isinstance(inventory, Inventory):
            raise TypeError("inventory must be an Inventory")
        if not isinstance(limits, ScanLimits):
            raise TypeError("limits must be a ScanLimits instance")
        self._inventory = inventory
        self._limits = limits
        self._descriptors = require_supported_platform()
        self._requested: set[RelPath] = set()
        self._bytes_read = 0
        self._files_read = 0
        self._binary_files = 0
        self._exhausted = False

    @property
    def statistics(self) -> ReadStatistics:
        return ReadStatistics(
            files_read=self._files_read,
            bytes_read=self._bytes_read,
            binary_files=self._binary_files,
        )

    @property
    def remaining_budget(self) -> int:
        return self._limits.max_total_read_bytes - self._bytes_read

    def read(self, path: RelPath) -> FileRead:
        """Read the inventoried regular file at ``path``. Each file may be read only once."""
        entry = self._eligible(path)
        self._requested.add(path)
        if self._exhausted:
            return FileRead(
                path, Classification.UNREAD, 0, skip_reason=SkipReason.READ_BUDGET_EXHAUSTED
            )
        size = entry.size
        if size is None:  # impossible: Entry requires a size for regular files
            raise ValueError("a regular file entry must have a size")
        oversized = size > self._limits.max_file_bytes
        planned = self._limits.binary_sniff_bytes if oversized else size
        if planned > self.remaining_budget:
            self._exhausted = True
            return FileRead(
                path, Classification.UNREAD, 0, skip_reason=SkipReason.READ_BUDGET_EXHAUSTED
            )
        opened = self._open_descriptor(entry) if self._descriptors else self._open_path(entry)
        if isinstance(opened, FileRead):
            return opened
        # One extra byte reveals growth of a file that was not oversized.
        limit = planned if oversized else min(planned + 1, self.remaining_budget)
        data, refused = self._read_bounded(entry, opened, limit, expected=planned)
        if refused is not None:
            return refused
        return self._classify(path, data, oversized=oversized)

    # -- eligibility and revalidation -------------------------------------------------------

    def _eligible(self, path: RelPath) -> Entry:
        if not isinstance(path, RelPath):
            raise TypeError("path must be a RelPath")
        entry = self._inventory.entry(path)
        if (
            entry is None
            or entry.kind is not EntryKind.FILE
            or name_key(entry.path.name) == GIT_NAME_KEY
        ):
            raise ValueError(f"'{path.display()}' is not a readable regular file of the inventory")
        if path in self._requested:
            raise ValueError(f"'{path.display()}' has already been read")
        return entry

    def _full_path(self, path: RelPath) -> str:
        names = []
        for depth in range(1, path.depth + 1):
            prefix = RelPath(path.parts[:depth])
            recorded = self._inventory.entry(prefix)
            if recorded is None:  # impossible for a valid inventory
                raise ValueError("the inventory does not contain every ancestor of the file")
            names.append(recorded.raw_name)
        return os.path.join(self._inventory.root.path, *names)

    def _refuse(
        self, entry: Entry, reason: SkipReason, detail: str | None = None, *, bytes_read: int = 0
    ) -> FileRead:
        return FileRead(
            entry.path, Classification.UNREAD, bytes_read, skip_reason=reason, skip_detail=detail
        )

    def _chain(self, path: RelPath) -> Chain:
        """Raw names and recorded identities of the directories containing ``path``."""
        chain = []
        for depth in range(1, path.depth):
            directory = self._inventory.entry(RelPath(path.parts[:depth]))
            if directory is None or directory.identity is None:
                raise ValueError("the inventory does not contain every ancestor of the file")
            chain.append((directory.raw_name, directory.identity))
        return tuple(chain)

    def _open_descriptor(self, entry: Entry) -> int | FileRead:
        """Descriptor-relative revalidation and open (RG-1). Returns an open descriptor or a
        refusal; nothing is left open on refusal."""
        chain = self._chain(entry.path)
        try:
            root = open_root(self._inventory.root)
        except OSError as error:
            return self._refuse(entry, mapped_reason(error), mapped_detail(error))
        try:
            try:
                parent = open_directory(root, chain)
            except OSError as error:
                return self._refuse(entry, mapped_reason(error), mapped_detail(error))
        finally:
            os.close(root)
        try:
            try:
                status = stat_at(parent, entry.raw_name)
            except OSError as error:
                return self._refuse(entry, reason_for_error(error), errno_name(error))
            kind = classify(status)
            if kind is EntryKind.OFFLINE:  # same order of checks as the path-based mode
                return self._refuse(entry, SkipReason.OFFLINE_FILE)
            if kind is not EntryKind.FILE or not _unchanged(status, entry):
                return self._refuse(entry, SkipReason.CHANGED_DURING_SCAN)
            try:
                return os.open(entry.raw_name, _OPEN_FLAGS, dir_fd=parent)
            except OSError as error:
                return self._refuse(entry, mapped_reason(error), errno_name(error))
        finally:
            os.close(parent)

    def _open_path(self, entry: Entry) -> int | FileRead:
        """Path-based revalidation and open (Windows)."""
        refused = self._revalidate(entry)
        if refused is not None:
            return refused
        try:
            return os.open(self._full_path(entry.path), _OPEN_FLAGS)
        except OSError as error:
            reason = (
                SkipReason.CHANGED_DURING_SCAN  # O_NOFOLLOW: the file became a link
                if error.errno == errno.ELOOP
                else reason_for_error(error)
            )
            return self._refuse(entry, reason, errno_name(error))

    def _revalidate(self, entry: Entry) -> FileRead | None:
        """Check every ancestor directory and the file itself before opening it."""
        root = self._inventory.root
        problem = verify_directory(root.path, root.identity)
        for depth in range(1, entry.depth):
            if problem is not None:
                break
            directory = self._inventory.entry(RelPath(entry.path.parts[:depth]))
            if directory is None or directory.identity is None:
                raise ValueError("the inventory does not contain every ancestor of the file")
            problem = verify_directory(self._full_path(directory.path), directory.identity)
        if problem is not None:
            return self._refuse(entry, problem.reason, problem.detail)
        try:
            status = os.lstat(self._full_path(entry.path))
        except OSError as error:
            return self._refuse(entry, reason_for_error(error), errno_name(error))
        kind = classify(status)
        if kind is EntryKind.OFFLINE:
            return self._refuse(entry, SkipReason.OFFLINE_FILE)
        if kind is not EntryKind.FILE or not _unchanged(status, entry):
            return self._refuse(entry, SkipReason.CHANGED_DURING_SCAN)
        return None

    # -- reading ----------------------------------------------------------------------------

    def _read_bounded(
        self, entry: Entry, descriptor: int, limit: int, *, expected: int
    ) -> tuple[bytes, FileRead | None]:
        """Read at most ``limit`` bytes from ``descriptor``, which this method closes."""
        buffer = bytearray()
        try:
            if not _unchanged(os.fstat(descriptor), entry):
                return b"", self._refuse(entry, SkipReason.CHANGED_DURING_SCAN)
            while len(buffer) < limit:
                chunk = os.read(descriptor, min(_CHUNK_BYTES, limit - len(buffer)))
                if not chunk:
                    break
                buffer += chunk
            after = os.fstat(descriptor)
        except OSError as error:
            return b"", self._refuse(
                entry, reason_for_error(error), errno_name(error), bytes_read=len(buffer)
            )
        finally:
            os.close(descriptor)
            self._bytes_read += len(buffer)
        if not _unchanged(after, entry) or len(buffer) != expected:
            return b"", self._refuse(entry, SkipReason.CHANGED_DURING_SCAN, bytes_read=len(buffer))
        return bytes(buffer), None

    def _classify(self, path: RelPath, data: bytes, *, oversized: bool) -> FileRead:
        binary = is_binary(data[: self._limits.binary_sniff_bytes])
        if oversized:
            if binary:
                self._binary_files += 1
                return FileRead(
                    path, Classification.BINARY, len(data), skip_reason=SkipReason.OVERSIZED_BINARY
                )
            return FileRead(
                path, Classification.UNREAD, len(data), skip_reason=SkipReason.FILE_TOO_LARGE
            )
        self._files_read += 1
        if binary:
            self._binary_files += 1
            return FileRead(path, Classification.BINARY, len(data))
        encoding = detect_encoding(data)
        return FileRead(
            path,
            Classification.TEXT,
            len(data),
            encoding=encoding,
            line_count=count_lines(data, encoding),
            content=Content(data, encoding),
        )


def _unchanged(status: os.stat_result, entry: Entry) -> bool:
    """Whether ``status`` still describes the recorded regular file (not a link or reparse
    point, same identity, size and modification time)."""
    attributes = getattr(status, "st_file_attributes", 0)
    return (
        stat.S_ISREG(status.st_mode)
        and not attributes & FILE_ATTRIBUTE_REPARSE_POINT
        and identity_of(status) == entry.identity
        and status.st_size == entry.size
        and status.st_mtime_ns == entry.mtime_ns
    )
