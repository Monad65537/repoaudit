"""Simulated descriptor-relative primitives for platforms that lack them (simulation only).

On Windows, ``os.open`` cannot open a directory and no function accepts ``dir_fd``, so the
descriptor-relative mode of ``scanner.py`` and ``reader.py`` (SPECIFICATION.md Section
5.11) never runs there. This helper emulates the primitives that mode uses so that its
control flow, error mapping, identity checks and descriptor lifecycle can be executed on
every platform:

- a *directory descriptor* is a token bound to the path and ``lstat`` result of the
  directory when it was opened; ``os.fstat`` returns that result, so an identity check
  compares the object that was opened;
- opening anything with ``O_NOFOLLOW`` (and every open relative to a token) fails with
  ``ELOOP`` when the final component is a symbolic link or a reparse point, as POSIX does
  for a symbolic link;
- ``os.stat(name, dir_fd=token, follow_symlinks=False)`` is ``os.lstat`` of the joined path;
- ``os.scandir(token)`` lists the token's path.

The emulation re-resolves the token's *path* for every relative operation, so it does not
reproduce the kernel guarantee that a descriptor keeps referring to a directory that was
moved. Tests that use it are labeled simulated and never count as RG-1 or RG-2 evidence;
``tests/acceptance/test_posix_access.py`` holds the real POSIX tests.
"""

import errno
import os
import stat

import pytest

import repoaudit.reader
import repoaudit.scanner

O_DIRECTORY = 0x0100_0000  # outside every flag the Windows C runtime defines
O_NOFOLLOW = 0x0200_0000
_REPARSE_POINT = 0x400
_FIRST_TOKEN = 1_000_000


def _is_link(status: os.stat_result) -> bool:
    return stat.S_ISLNK(status.st_mode) or bool(
        getattr(status, "st_file_attributes", 0) & _REPARSE_POINT
    )


class DescriptorEmulator:
    """Install emulated descriptor-relative primitives with ``monkeypatch``."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.real_open, self.real_close, self.real_dup = os.open, os.close, os.dup
        self.real_fstat, self.real_stat, self.real_lstat = os.fstat, os.stat, os.lstat
        self.real_scandir = os.scandir
        self.directories: dict[int, tuple[str, os.stat_result]] = {}
        self.files: set[int] = set()
        self.file_opens: list[str] = []
        self.directory_opens: list[str] = []
        self.peak = 0
        self._next = _FIRST_TOKEN
        self.fail_directory_open: dict[str, OSError] = {}
        directory = os.O_DIRECTORY if hasattr(os, "O_DIRECTORY") else O_DIRECTORY
        nofollow = os.O_NOFOLLOW if hasattr(os, "O_NOFOLLOW") else O_NOFOLLOW
        self.o_directory, self.o_nofollow = directory, nofollow
        monkeypatch.setattr(os, "O_DIRECTORY", directory, raising=False)
        monkeypatch.setattr(os, "O_NOFOLLOW", nofollow, raising=False)
        for name in ("open", "close", "dup", "fstat", "stat", "scandir"):
            monkeypatch.setattr(os, name, getattr(self, name))
        monkeypatch.setattr(repoaudit.scanner, "require_supported_platform", lambda: True)
        monkeypatch.setattr(repoaudit.reader, "require_supported_platform", lambda: True)

    @property
    def open_descriptors(self) -> int:
        return len(self.directories) + len(self.files)

    def _resolve(self, path: object, dir_fd: int | None) -> str:
        name = os.fspath(path)  # type: ignore[arg-type]
        if dir_fd is None:
            return name
        if dir_fd not in self.directories:
            raise OSError(errno.EBADF, "bad descriptor")
        if not name or os.sep in name or (os.altsep and os.altsep in name):
            raise AssertionError(f"descriptor-relative name is not one component: {name!r}")
        return os.path.join(self.directories[dir_fd][0], name)

    def _token(self, full: str, status: os.stat_result) -> int:
        token, self._next = self._next, self._next + 1
        self.directories[token] = (full, status)
        self.peak = max(self.peak, self.open_descriptors)
        return token

    def open(
        self, path: object, flags: int, mode: int = 0o777, *, dir_fd: int | None = None
    ) -> int:
        full = self._resolve(path, dir_fd)
        nofollow = bool(flags & self.o_nofollow) or dir_fd is not None
        if flags & self.o_directory:
            self.directory_opens.append(full)
            failure = self.fail_directory_open.get(os.path.normcase(full))
            if failure is not None:
                raise failure
            status = self.real_lstat(full)
            if nofollow and _is_link(status):
                raise OSError(errno.ELOOP, "too many levels of symbolic links")
            if not stat.S_ISDIR(status.st_mode):
                raise OSError(errno.ENOTDIR, "not a directory")
            return self._token(full, status)
        if nofollow and _is_link(self.real_lstat(full)):
            raise OSError(errno.ELOOP, "too many levels of symbolic links")
        descriptor = self.real_open(full, flags & ~(self.o_directory | self.o_nofollow), mode)
        self.files.add(descriptor)
        self.file_opens.append(full)
        self.peak = max(self.peak, self.open_descriptors)
        return descriptor

    def close(self, descriptor: int) -> None:
        if descriptor in self.directories:
            del self.directories[descriptor]
            return
        self.files.discard(descriptor)
        self.real_close(descriptor)

    def dup(self, descriptor: int) -> int:
        if descriptor in self.directories:
            return self._token(*self.directories[descriptor])
        return self.real_dup(descriptor)

    def fstat(self, descriptor: int) -> os.stat_result:
        if descriptor in self.directories:
            return self.directories[descriptor][1]
        return self.real_fstat(descriptor)

    def stat(
        self, path: object, *, dir_fd: int | None = None, follow_symlinks: bool = True
    ) -> os.stat_result:
        if dir_fd is None:
            return self.real_stat(path, follow_symlinks=follow_symlinks)  # type: ignore[arg-type]
        full = self._resolve(path, dir_fd)
        return self.real_stat(full) if follow_symlinks else self.real_lstat(full)

    def scandir(self, path: object = "."):  # mirrors os.scandir
        if isinstance(path, int):
            if path not in self.directories:
                raise OSError(errno.EBADF, "bad descriptor")
            return self.real_scandir(self.directories[path][0])
        return self.real_scandir(path)  # type: ignore[arg-type]
