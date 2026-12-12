"""Narrowly scoped fault injection for file-system races and unavailable capabilities.

Each helper wraps one ``os`` function and changes its behavior only for the exact paths a
test names; every other call is passed through unchanged. Tests install the wrappers with
``monkeypatch`` so they are removed afterwards.

The path-keyed wrappers simulate faults in the *path-based* access mode (SPECIFICATION.md
Section 5.11). A test that installs one calls ``force_path_mode`` first, so that on a POSIX
platform, where the descriptor-relative mode is used by default, the simulation still
reaches the code it targets. Descriptor-mode races are exercised on real file systems by
``tests/unit/test_descriptor_access.py``.
"""

import os
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest

import repoaudit.reader
import repoaudit.scanner


def force_path_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the scanner and reader use the path-based mode for this test (simulation only;
    production never selects it on a platform with descriptor-relative access)."""
    monkeypatch.setattr(repoaudit.scanner, "require_supported_platform", lambda: False)
    monkeypatch.setattr(repoaudit.reader, "require_supported_platform", lambda: False)


StatHook = Callable[[os.stat_result], object]


def same_path(left: object, right: object) -> bool:
    return os.path.normcase(os.fspath(left)) == os.path.normcase(os.fspath(right))  # type: ignore[arg-type]


def fake_status(real: os.stat_result, **overrides: int) -> SimpleNamespace:
    """A stat-like object copied from ``real`` with selected fields replaced."""
    values = {
        "st_mode": real.st_mode,
        "st_ino": real.st_ino,
        "st_dev": real.st_dev,
        "st_size": real.st_size,
        "st_mtime_ns": real.st_mtime_ns,
        "st_file_attributes": getattr(real, "st_file_attributes", 0),
        "st_reparse_tag": getattr(real, "st_reparse_tag", 0),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


class LstatPatch:
    """Replace ``os.lstat`` results for chosen paths (or raise errors for them)."""

    def __init__(self) -> None:
        self.real = os.lstat
        self.rules: list[tuple[Path, Callable[[os.stat_result], object]]] = []
        self.calls: list[str] = []

    def on(self, path: Path, hook: Callable[[os.stat_result], object]) -> "LstatPatch":
        self.rules.append((path, hook))
        return self

    def __call__(self, path: object, *args: object, **kwargs: object) -> object:
        self.calls.append(os.fspath(path))  # type: ignore[arg-type]
        for target, hook in self.rules:
            if same_path(path, target):
                return hook(self.real(path, *args, **kwargs))  # type: ignore[arg-type]
        return self.real(path, *args, **kwargs)  # type: ignore[arg-type]


def raising(error: OSError) -> Callable[[os.stat_result], object]:
    def hook(_: os.stat_result) -> object:
        raise error

    return hook


class ScandirPatch:
    """Wrap ``os.scandir`` to count yielded entries, inject errors or run a callback when a
    listing is closed (that is, after the scanner has taken the names it needs)."""

    def __init__(self) -> None:
        self.real = os.scandir
        self.yielded = 0
        self.errors: dict[str, tuple[int, OSError]] = {}
        self.on_close: dict[str, Callable[[], None]] = {}

    def fail(self, path: Path, error: OSError, *, after: int = 0) -> "ScandirPatch":
        self.errors[os.path.normcase(os.fspath(path))] = (after, error)
        return self

    def when_closed(self, path: Path, callback: Callable[[], None]) -> "ScandirPatch":
        self.on_close[os.path.normcase(os.fspath(path))] = callback
        return self

    def __call__(self, path: object = ".") -> "_Listing":
        key = os.path.normcase(os.fspath(path))  # type: ignore[arg-type]
        failure = self.errors.get(key)
        if failure is not None and failure[0] == 0:
            raise failure[1]
        return _Listing(self, self.real(path), failure, self.on_close.get(key))  # type: ignore[arg-type]


class _Listing:
    def __init__(self, owner: ScandirPatch, inner, failure, callback) -> None:
        self._owner = owner
        self._inner = inner
        self._failure = failure
        self._callback = callback

    def __enter__(self) -> "_Listing":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self._inner.close()
        if self._callback is not None:
            self._callback()

    def __iter__(self) -> Iterator[os.DirEntry]:
        for count, item in enumerate(self._inner):
            if self._failure is not None and count == self._failure[0]:
                raise self._failure[1]
            self._owner.yielded += 1
            yield item

    def close(self) -> None:
        self._inner.close()
