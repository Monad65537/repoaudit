"""Bounded, link-safe and deterministic traversal (SPECIFICATION.md Sections 5.2, 5.3, 5.7).

The scanner lists directories and reads entry metadata without following links. It never
opens a regular file and never writes anything. Every listing is all-or-nothing: a directory
whose listing fails or exceeds a limit contributes no entries, so the result never depends
on the order in which the operating system returns names.

Two access modes exist (SPECIFICATION.md Section 5.11):

- *Descriptor-relative* (POSIX, release gate RG-1): the validated root is opened once as a
  directory descriptor; every directory is reached from it one component at a time with
  ``os.open(name, O_DIRECTORY | O_NOFOLLOW, dir_fd=parent)`` and its identity is checked with
  ``os.fstat``; entries are listed with ``os.scandir(descriptor)`` and inspected with
  ``os.stat(name, dir_fd=descriptor, follow_symlinks=False)``. These helpers are also used
  by ``reader.py``. Directories are the only objects this module opens.
- *Path-based* (Windows): ``os.lstat`` and ``os.scandir`` on absolute paths, with identity
  revalidation before and after each listing (Limitations L9 and L14).

A POSIX platform without the required primitives is refused rather than scanned with the
weaker path-based mode (``unsupported_platform``).
"""

import errno
import os
import stat
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final

from repoaudit.errors import ErrorCode, OperationalError
from repoaudit.exclusions import VENV_MARKER_KEY, exclusion_group, has_dotnet_project
from repoaudit.limits import DEFAULT_LIMITS, ScanLimits
from repoaudit.models import (
    GIT_NAME_KEY,
    Entry,
    EntryKind,
    Exclusion,
    ExclusionGroup,
    Inventory,
    ScanStatistics,
    Skip,
    SkipReason,
)
from repoaudit.paths import RelPath, ScanRoot, errno_name, name_key, normalize_name

# Windows file attributes and reparse-tag bits (SPECIFICATION.md Section 5.2). They are
# defined here because the ``stat`` module does not provide the recall attributes. On other
# platforms ``st_file_attributes`` does not exist and these checks never apply.
FILE_ATTRIBUTE_REPARSE_POINT: Final = 0x400
FILE_ATTRIBUTE_OFFLINE: Final = 0x1000
FILE_ATTRIBUTE_RECALL_ON_OPEN: Final = 0x40000
FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS: Final = 0x400000
REPARSE_TAG_NAME_SURROGATE: Final = 0x20000000
_OFFLINE_ATTRIBUTES: Final = (
    FILE_ATTRIBUTE_OFFLINE | FILE_ATTRIBUTE_RECALL_ON_OPEN | FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS
)
_MISSING_ERRNOS: Final = frozenset({errno.ENOENT, errno.ENOTDIR})
_PERMISSION_ERRNOS: Final = frozenset({errno.EACCES, errno.EPERM})
# ``O_NOFOLLOW`` on a symbolic link fails with ELOOP (Linux, macOS) or EMLINK (FreeBSD).
NOFOLLOW_ERRNOS: Final = frozenset({errno.ELOOP, getattr(errno, "EMLINK", errno.ELOOP)})

POSIX: Final = os.name == "posix"

Chain = tuple[tuple[str, tuple[int, int]], ...]
"""Raw names and recorded identities of the directories from the root to a directory."""


# Evaluated once, when the module is imported, from the interpreter's own primitives: the
# capability is a property of the platform, so the access mode cannot change during a run.
_DESCRIPTOR_ACCESS: Final = (
    POSIX
    and hasattr(os, "O_DIRECTORY")
    and hasattr(os, "O_NOFOLLOW")
    and os.open in os.supports_dir_fd
    and os.stat in os.supports_dir_fd
    and os.stat in os.supports_follow_symlinks
    and os.scandir in os.supports_fd
)


def descriptor_access() -> bool:
    """Whether this platform provides every primitive of descriptor-relative access."""
    return _DESCRIPTOR_ACCESS


def require_supported_platform() -> bool:
    """Return whether descriptor-relative access is used; refuse a POSIX platform that
    lacks it instead of silently using the weaker path-based mode (RG-1)."""
    if descriptor_access():
        return True
    if POSIX:
        raise OperationalError(
            ErrorCode.UNSUPPORTED_PLATFORM,
            "this platform does not provide descriptor-relative file access",
        )
    return False


def directory_flags() -> int:
    """Flags for opening a directory descriptor: never a link, never anything else, never
    blocking, never inherited."""
    return (
        os.O_RDONLY
        | os.O_DIRECTORY
        | os.O_NOFOLLOW
        | getattr(os, "O_CLOEXEC", 0)
        | getattr(os, "O_NONBLOCK", 0)
    )


class IdentityMismatchError(OSError):
    """A directory reached through descriptors is not the recorded directory."""


def mapped_reason(error: OSError) -> SkipReason:
    """``reason_for_error`` plus the no-follow refusal of a link (descriptor mode)."""
    if isinstance(error, IdentityMismatchError) or error.errno in NOFOLLOW_ERRNOS:
        return SkipReason.CHANGED_DURING_SCAN
    return reason_for_error(error)


def mapped_detail(error: OSError) -> str | None:
    return None if isinstance(error, IdentityMismatchError) else errno_name(error)


def _check_directory(descriptor: int, identity: tuple[int, int]) -> None:
    status = os.fstat(descriptor)
    if not stat.S_ISDIR(status.st_mode) or identity_of(status) != identity:
        raise IdentityMismatchError(errno.ESTALE, "changed")


def open_root(root: ScanRoot) -> int:
    """Open the validated root as a directory descriptor and verify its identity.

    The root path is the only absolute path opened in descriptor mode. It was resolved by
    ``os.path.realpath`` during validation, so its last component is not a link; the
    identity check rejects a directory that replaced it since validation.
    """
    descriptor = os.open(root.path, directory_flags())
    try:
        _check_directory(descriptor, root.identity)
    except BaseException:
        os.close(descriptor)
        raise
    return descriptor


def open_directory(root_descriptor: int, chain: Chain) -> int:
    """Open the directory at ``chain`` relative to ``root_descriptor``, one no-follow
    component at a time, checking each component's identity.

    The caller owns the returned descriptor. At most two descriptors besides the root
    descriptor are open at any moment, and all of them are closed if any step fails.
    """
    current = os.dup(root_descriptor)
    try:
        for raw_name, identity in chain:
            child = os.open(raw_name, directory_flags(), dir_fd=current)
            os.close(current)
            current = child
            _check_directory(current, identity)
    except BaseException:
        os.close(current)
        raise
    return current


def stat_at(directory: int, raw_name: str) -> os.stat_result:
    """Metadata of ``raw_name`` inside the directory descriptor, never following links."""
    return os.stat(raw_name, dir_fd=directory, follow_symlinks=False)


def classify(status: os.stat_result, *, link_hint: bool = False) -> EntryKind:
    """Classify ``lstat`` metadata in the order of SPECIFICATION.md Section 5.2.

    ``link_hint`` carries ``DirEntry.is_symlink() or DirEntry.is_junction()``; when either
    source reports a link, the entry is a link.
    """
    if link_hint or stat.S_ISLNK(status.st_mode):
        return EntryKind.LINK
    attributes = getattr(status, "st_file_attributes", 0)
    is_reparse_point = bool(attributes & FILE_ATTRIBUTE_REPARSE_POINT)
    if is_reparse_point and getattr(status, "st_reparse_tag", 0) & REPARSE_TAG_NAME_SURROGATE:
        return EntryKind.LINK
    if attributes & _OFFLINE_ATTRIBUTES:
        return EntryKind.OFFLINE
    if is_reparse_point:
        return EntryKind.REPARSE_POINT
    if stat.S_ISDIR(status.st_mode):
        return EntryKind.DIRECTORY
    if stat.S_ISREG(status.st_mode):
        return EntryKind.FILE
    return EntryKind.SPECIAL


def identity_of(status: os.stat_result) -> tuple[int, int]:
    """Return ``(st_dev, st_ino)``. Callers must pass ``lstat`` or ``fstat`` results."""
    return (status.st_dev, status.st_ino)


def reason_for_error(error: OSError) -> SkipReason:
    """Map an ``OSError`` to a skip reason (SPECIFICATION.md Sections 5.4 and 5.10).

    A missing entry means the tree changed after it was listed.
    """
    if error.errno in _MISSING_ERRNOS or isinstance(error, FileNotFoundError | NotADirectoryError):
        return SkipReason.CHANGED_DURING_SCAN
    if error.errno in _PERMISSION_ERRNOS or isinstance(error, PermissionError):
        return SkipReason.PERMISSION_DENIED
    return SkipReason.IO_ERROR


def verify_directory(path: str, identity: tuple[int, int]) -> Skip | None:
    """Check that ``path`` is still the recorded directory and not a link or reparse point.

    Returns ``None`` on success, otherwise a skip at the root path that the caller relocates.
    """
    try:
        status = os.lstat(path)
    except OSError as error:
        return Skip(RelPath(), reason_for_error(error), errno_name(error))
    if classify(status) is not EntryKind.DIRECTORY or identity_of(status) != identity:
        return Skip(RelPath(), SkipReason.CHANGED_DURING_SCAN)
    return None


@dataclass(frozen=True, slots=True)
class _Observed:
    """A listed name with its ``lstat`` metadata, before it is recorded."""

    path: RelPath
    raw_name: str
    full_path: str
    kind: EntryKind
    status: os.stat_result


@dataclass(frozen=True, slots=True)
class _Pending:
    path: RelPath
    full_path: str
    identity: tuple[int, int]
    chain: Chain = ()


def scan(root: ScanRoot, limits: ScanLimits = DEFAULT_LIMITS) -> Inventory:
    """Traverse ``root`` breadth-first and return its immutable inventory."""
    if not isinstance(root, ScanRoot):
        raise TypeError("root must be a ScanRoot from validate_root()")
    if not isinstance(limits, ScanLimits):
        raise TypeError("limits must be a ScanLimits instance")
    descriptors = require_supported_platform()
    return _Scanner(root, limits, descriptors=descriptors).run()


class _Scanner:
    def __init__(self, root: ScanRoot, limits: ScanLimits, *, descriptors: bool) -> None:
        self._root = root
        self._limits = limits
        self._descriptors = descriptors
        self._root_descriptor: int | None = None
        self._entries: list[Entry] = []
        self._excluded: list[Exclusion] = []
        self._skips: dict[tuple[RelPath, SkipReason], Skip] = {}
        self._incomplete: set[RelPath] = set()
        self._examined = 0
        self._listed = 0
        self._stopped = False
        self._vcs: str | None = None

    def run(self) -> Inventory:
        if self._descriptors:
            try:
                self._root_descriptor = open_root(self._root)
            except OSError as error:
                self._gap(
                    RelPath(), mapped_reason(error), mapped_detail(error), incomplete=RelPath()
                )
                return self._inventory()
        try:
            queue: deque[_Pending] = deque(
                [_Pending(RelPath(), self._root.path, self._root.identity)]
            )
            while queue:
                directory = queue.popleft()
                if self._stopped:
                    self._gap(directory.path, SkipReason.ENTRY_LIMIT, incomplete=directory.path)
                    continue
                queue.extend(self._process(directory))
        finally:
            if self._root_descriptor is not None:
                os.close(self._root_descriptor)
                self._root_descriptor = None
        return self._inventory()

    # -- recording ------------------------------------------------------------------------

    def _gap(
        self,
        path: RelPath,
        reason: SkipReason,
        detail: str | None = None,
        *,
        incomplete: RelPath | None = None,
    ) -> None:
        self._skips.setdefault((path, reason), Skip(path, reason, detail))
        if incomplete is not None:
            self._incomplete.add(incomplete)

    def _inventory(self) -> Inventory:
        entries = tuple(sorted(self._entries, key=lambda entry: entry.path))
        kinds = [entry.kind for entry in entries]
        statistics = ScanStatistics(
            entries_examined=self._examined,
            directories_listed=self._listed,
            files_seen=kinds.count(EntryKind.FILE),
            links_skipped=kinds.count(EntryKind.LINK),
            special_files_skipped=kinds.count(EntryKind.SPECIAL),
            directories_excluded=len(self._excluded),
        )
        return Inventory(
            root=self._root,
            vcs=self._vcs,
            entries=entries,
            excluded=tuple(sorted(self._excluded, key=lambda item: item.path)),
            skips=tuple(sorted(self._skips.values(), key=lambda skip: skip.sort_key)),
            incomplete_directories=tuple(sorted(self._incomplete)),
            statistics=statistics,
        )

    # -- listing --------------------------------------------------------------------------

    def _list(self, directory: _Pending, descriptor: int | None) -> list[tuple[str, bool]] | None:
        """List ``directory`` completely within the limits, or record why it was not.

        In descriptor mode ``descriptor`` is the verified directory; otherwise the path is
        revalidated before and after the listing.
        """
        if descriptor is None:
            problem = verify_directory(directory.full_path, directory.identity)
            if problem is not None:
                self._gap(directory.path, problem.reason, problem.detail, incomplete=directory.path)
                return None
        remaining = self._limits.max_entries - self._examined
        # Never take more names than needed to decide a limit: bounded memory and work.
        cap = min(self._limits.max_directory_entries, remaining) + 1
        names: list[tuple[str, bool]] = []
        try:
            with os.scandir(directory.full_path if descriptor is None else descriptor) as iterator:
                for item in iterator:
                    names.append((item.name, item.is_symlink() or item.is_junction()))
                    if len(names) >= cap:
                        break
        except OSError as error:
            self._examined += len(names)
            self._gap(
                directory.path,
                reason_for_error(error),
                errno_name(error),
                incomplete=directory.path,
            )
            return None
        self._examined += len(names)
        if len(names) > remaining:
            self._stopped = True
            self._gap(directory.path, SkipReason.ENTRY_LIMIT, incomplete=directory.path)
            return None
        if len(names) > self._limits.max_directory_entries:
            self._gap(directory.path, SkipReason.DIRECTORY_ENTRY_LIMIT, incomplete=directory.path)
            return None
        problem = self._verify_after_listing(directory)
        if problem is not None:  # replaced or moved while it was being listed
            self._gap(directory.path, problem.reason, problem.detail, incomplete=directory.path)
            return None
        return names

    def _verify_after_listing(self, directory: _Pending) -> Skip | None:
        if self._root_descriptor is None:
            return verify_directory(directory.full_path, directory.identity)
        # The listing came from the verified descriptor; check that the directory is still
        # reachable at its place in the tree, so that a directory moved out of the tree
        # while it was listed contributes nothing.
        try:
            os.close(open_directory(self._root_descriptor, directory.chain))
        except OSError as error:
            return Skip(RelPath(), mapped_reason(error), mapped_detail(error))
        return None

    def _observe(
        self, directory: _Pending, names: Iterable[tuple[str, bool]], descriptor: int | None
    ) -> tuple[list[_Observed], list[Skip]]:
        """Read ``lstat`` metadata of every listed name, in sort-key order.

        Gaps are returned rather than recorded, because they must be discarded if the
        directory turns out to be an excluded virtual environment.
        """
        observed: list[_Observed] = []
        gaps: list[Skip] = []
        seen: set[str] = set()
        for raw_name, link_hint in sorted(
            names, key=lambda item: (normalize_name(item[0]), item[0])
        ):
            path = directory.path.child(raw_name)
            if path.name in seen:
                gaps.append(Skip(path, SkipReason.NAME_COLLISION))
                continue
            seen.add(path.name)
            full_path = os.path.join(directory.full_path, raw_name)
            try:
                if descriptor is None:
                    status = os.lstat(full_path)
                else:
                    status = stat_at(descriptor, raw_name)
            except OSError as error:
                gaps.append(Skip(path, reason_for_error(error), errno_name(error)))
                continue
            kind = classify(status, link_hint=link_hint)
            observed.append(_Observed(path, raw_name, full_path, kind, status))
        return observed, gaps

    def _process(self, directory: _Pending) -> list[_Pending]:
        if self._root_descriptor is None:
            return self._process_listed(directory, None)
        try:
            descriptor = open_directory(self._root_descriptor, directory.chain)
        except OSError as error:
            self._gap(
                directory.path,
                mapped_reason(error),
                mapped_detail(error),
                incomplete=directory.path,
            )
            return []
        try:
            return self._process_listed(directory, descriptor)
        finally:
            os.close(descriptor)

    def _process_listed(self, directory: _Pending, descriptor: int | None) -> list[_Pending]:
        names = self._list(directory, descriptor)
        if names is None:
            return []
        observed, gaps = self._observe(directory, names, descriptor)
        if not directory.path.is_root and any(
            item.kind is EntryKind.FILE and name_key(item.path.name) == VENV_MARKER_KEY
            for item in observed
        ):
            self._exclude(directory.path, ExclusionGroup.VIRTUAL_ENVIRONMENT)
            return []
        for gap in gaps:  # a child that could not be inspected leaves its parent incomplete
            self._gap(gap.path, gap.reason, gap.detail, incomplete=directory.path)
        self._listed += 1
        dotnet = has_dotnet_project(
            item.path.name for item in observed if item.kind is EntryKind.FILE
        )
        children: list[_Pending] = []
        for item in observed:
            child = self._record(item, sibling_dotnet_project=dotnet, parent_chain=directory.chain)
            if child is not None:
                children.append(child)
        return children

    def _exclude(self, path: RelPath, group: ExclusionGroup) -> None:
        self._excluded.append(Exclusion(path, group))
        self._gap(path, SkipReason.EXCLUDED)

    def _record(
        self, item: _Observed, *, sibling_dotnet_project: bool, parent_chain: Chain
    ) -> _Pending | None:
        path, kind, status = item.path, item.kind, item.status
        is_git = path.depth == 1 and name_key(path.name) == GIT_NAME_KEY
        if is_git and kind in (EntryKind.FILE, EntryKind.DIRECTORY):
            self._vcs = "git"
        if kind is EntryKind.FILE:
            self._entries.append(
                Entry(
                    path,
                    kind,
                    item.raw_name,
                    size=status.st_size,
                    identity=identity_of(status),
                    mtime_ns=status.st_mtime_ns,
                )
            )
            return None
        if kind is not EntryKind.DIRECTORY:
            self._entries.append(Entry(path, kind, item.raw_name))
            if kind is EntryKind.LINK:
                self._gap(path, SkipReason.LINK_NOT_FOLLOWED)
            elif kind is EntryKind.SPECIAL:
                self._gap(path, SkipReason.SPECIAL_FILE)
            else:
                reason = (
                    SkipReason.OFFLINE_FILE
                    if kind is EntryKind.OFFLINE
                    else SkipReason.UNSUPPORTED_REPARSE_POINT
                )
                # A directory-like entry that cannot be listed leaves its subtree uninspected.
                self._gap(path, reason, incomplete=path if stat.S_ISDIR(status.st_mode) else None)
            return None
        identity = identity_of(status)
        self._entries.append(Entry(path, kind, item.raw_name, identity=identity))
        group = exclusion_group(path.name, sibling_dotnet_project=sibling_dotnet_project)
        if group is not None:
            self._exclude(path, group)
            return None
        if path.depth > self._limits.max_depth:
            self._gap(path, SkipReason.DEPTH_LIMIT, incomplete=path)
            return None
        return _Pending(path, item.full_path, identity, (*parent_chain, (item.raw_name, identity)))
