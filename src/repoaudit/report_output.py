"""Exclusive staging and atomic publication of an external report (Spec 8.3)."""

import errno
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from secrets import token_hex

from repoaudit.errors import ErrorCode, OperationalError, RepoAuditError
from repoaudit.paths import (
    OutputPath,
    ScanRoot,
    errno_name,
    output_parent_ids,
    validate_output_path,
)

# os.replace has the same dir_fd support as os.rename, which is the function listed by os.
_DIRECTORY_IO = (
    {os.open, os.stat, os.unlink, os.rename} <= os.supports_dir_fd
    and os.stat in os.supports_follow_symlinks
    and hasattr(os, "O_DIRECTORY")
    and hasattr(os, "O_NOFOLLOW")
)
_TEMP_FLAGS = (
    os.O_WRONLY
    | os.O_CREAT
    | os.O_EXCL
    | getattr(os, "O_BINARY", 0)
    | getattr(os, "O_NOINHERIT", 0)
    | getattr(os, "O_NOFOLLOW", 0)
)


def _changed() -> OperationalError:
    return OperationalError(ErrorCode.OUTPUT_WRITE_FAILED, "the report destination changed")


def _revalidate(output: OutputPath, root: ScanRoot) -> None:
    try:
        current = validate_output_path(output.requested, root)
    except RepoAuditError as error:
        raise OperationalError(
            ErrorCode.OUTPUT_WRITE_FAILED, f"report destination revalidation failed ({error.code})"
        ) from None
    if current != output:
        raise _changed()


def _identity(status: os.stat_result) -> tuple[int, int]:
    return (status.st_dev, status.st_ino)


@contextmanager
def _directory(output: OutputPath, parent: Path) -> Iterator[int | None]:
    if not _DIRECTORY_IO:
        yield None
        return
    descriptor = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        if _identity(os.fstat(descriptor)) != output.parent_identity:
            raise _changed()
        yield descriptor
    finally:
        os.close(descriptor)


def _stage(parent: Path, directory: int | None, destination: str) -> tuple[int, str]:
    for _ in range(16):
        name = f".repoaudit-{token_hex(8)}.tmp"
        if os.path.normcase(name) == os.path.normcase(destination):
            continue
        filename = str(parent / name) if directory is None else name
        try:
            return os.open(filename, _TEMP_FLAGS, 0o600, dir_fd=directory), filename
        except FileExistsError:
            continue
    raise FileExistsError(errno.EEXIST, "could not reserve a temporary report name")


def _write_bytes(descriptor: int, payload: bytes) -> None:
    pending = memoryview(payload)
    while pending:
        count = os.write(descriptor, pending)
        if count <= 0:
            raise OSError(errno.EIO, "incomplete report write")
        pending = pending[count:]


def _check_stage(filename: str, directory: int | None, identity: tuple[int, int]) -> None:
    if _identity(os.stat(filename, dir_fd=directory, follow_symlinks=False)) != identity:
        raise _changed()


def _discard(
    filename: str,
    directory: int | None,
    identity: tuple[int, int],
    output: OutputPath,
    root: ScanRoot,
) -> None:
    if directory is None:
        # Without a pinned directory, only clean up when the original path is still safe.
        try:
            parents = output_parent_ids(Path(output.path).parent, root)
        except RepoAuditError:
            return
        if parents != output.parent_ids:
            return
    try:
        if _identity(os.stat(filename, dir_fd=directory, follow_symlinks=False)) == identity:
            os.unlink(filename, dir_fd=directory)
    except FileNotFoundError:
        pass  # The staged name is already gone.


def _publish(
    payload: bytes, output: OutputPath, parent: Path, directory: int | None, root: ScanRoot
) -> None:
    target = Path(output.path)
    descriptor, temporary = _stage(parent, directory, target.name)
    identity = None
    published = False
    try:
        try:
            identity = _identity(os.fstat(descriptor))
            _revalidate(output, root)
            _check_stage(temporary, directory, identity)
            _write_bytes(descriptor, payload)
        finally:
            os.close(descriptor)
        _revalidate(output, root)
        _check_stage(temporary, directory, identity)
        destination = output.path if directory is None else target.name
        os.replace(temporary, destination, src_dir_fd=directory, dst_dir_fd=directory)
        published = True
    finally:
        if not published and identity is not None:
            _discard(temporary, directory, identity, output, root)


def write_report(payload: bytes, output: OutputPath, root: ScanRoot) -> None:
    """Publish an already encoded report, replacing the destination as a directory entry."""
    parent = Path(output.path).parent
    try:
        _revalidate(output, root)
        with _directory(output, parent) as directory:
            _revalidate(output, root)
            _publish(payload, output, parent, directory, root)
    except OSError as error:
        raise OperationalError(
            ErrorCode.OUTPUT_WRITE_FAILED, f"could not write the report ({errno_name(error)})"
        ) from None
