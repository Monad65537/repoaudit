"""File-system capability probes and helpers for creating unusual entries.

Every probe performs the real operation in a scratch directory, so tests skip because a
capability is missing, never because of the operating system's name. ``require_*``
functions call ``pytest.skip`` with the reason reported by the probe.
"""

import contextlib
import os
import shutil
import stat
from pathlib import Path

import pytest

FILE_ATTRIBUTE_NORMAL = 0x80
FILE_ATTRIBUTE_OFFLINE = 0x1000


def _scratch(base: Path, name: str) -> Path:
    path = base / f".probe-{name}"
    path.mkdir(parents=True)
    return path


def make_symlink(link: Path, target: Path, *, directory: bool = False) -> None:
    os.symlink(target, link, target_is_directory=directory)


def make_junction(link: Path, target: Path) -> None:
    import _winapi  # available on Windows only; callers probe first

    _winapi.CreateJunction(str(target), str(link))


def symlink_skip_reason(base: Path, *, directory: bool = False) -> str | None:
    scratch = _scratch(base, "symlink")
    try:
        target = scratch / "target"
        if directory:
            target.mkdir()
        else:
            target.write_text("x", encoding="utf-8")
        make_symlink(scratch / "link", target, directory=directory)
    except (OSError, NotImplementedError) as error:
        reason = type(error).__name__
        if isinstance(error, OSError):
            reason = f"{reason}: {error.errno}"
        return f"symbolic links cannot be created here ({reason})"
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return None


def junction_skip_reason(base: Path) -> str | None:
    scratch = _scratch(base, "junction")
    try:
        (scratch / "target").mkdir()
        make_junction(scratch / "link", scratch / "target")
        if not (scratch / "link").is_junction():
            return "created a junction but it is not reported as one"
    except ImportError:
        return "junctions are not supported on this platform (no _winapi.CreateJunction)"
    except OSError as error:
        return f"junctions cannot be created here (errno {error.errno})"
    finally:
        with contextlib.suppress(OSError):
            os.rmdir(scratch / "link")
        shutil.rmtree(scratch, ignore_errors=True)
    return None


def set_file_attributes(path: Path, attributes: int) -> bool:
    """Set Windows file attributes through the Win32 API; return success."""
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    except (ImportError, AttributeError):
        return False
    return bool(kernel32.SetFileAttributesW(str(path), attributes))


def offline_attribute_skip_reason(base: Path) -> str | None:
    scratch = _scratch(base, "offline")
    try:
        probe = scratch / "file"
        probe.write_text("x", encoding="utf-8")
        if not set_file_attributes(probe, FILE_ATTRIBUTE_OFFLINE):
            return "the offline file attribute cannot be set on this platform"
        attributes = getattr(os.lstat(probe), "st_file_attributes", 0)
        set_file_attributes(probe, FILE_ATTRIBUTE_NORMAL)
        if not attributes & FILE_ATTRIBUTE_OFFLINE:
            return "the file system does not report the offline attribute"
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return None


def fifo_skip_reason(base: Path) -> str | None:
    if not hasattr(os, "mkfifo"):
        return "named pipes (os.mkfifo) are not available on this platform"
    scratch = _scratch(base, "fifo")
    try:
        os.mkfifo(scratch / "pipe")
    except OSError as error:
        return f"named pipes cannot be created here (errno {error.errno})"
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return None


def descriptor_access_skip_reason(base: Path) -> str | None:
    """Whether descriptor-relative primitives work here (SPECIFICATION.md Section 5.11)."""
    missing = [
        name
        for name, available in (
            ("O_DIRECTORY", hasattr(os, "O_DIRECTORY")),
            ("O_NOFOLLOW", hasattr(os, "O_NOFOLLOW")),
            ("os.open(dir_fd=)", os.open in os.supports_dir_fd),
            ("os.stat(dir_fd=)", os.stat in os.supports_dir_fd),
            ("os.stat(follow_symlinks=False)", os.stat in os.supports_follow_symlinks),
            ("os.scandir(fd)", os.scandir in os.supports_fd),
        )
        if not available
    ]
    if missing:
        return f"descriptor-relative primitives are not available here: {', '.join(missing)}"
    scratch = _scratch(base, "descriptors")
    try:
        (scratch / "child").mkdir()
        descriptor = os.open(scratch, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            child = os.open("child", os.O_RDONLY | os.O_DIRECTORY, dir_fd=descriptor)
            os.close(child)
            os.stat("child", dir_fd=descriptor, follow_symlinks=False)
            with os.scandir(descriptor) as iterator:
                names = [item.name for item in iterator]
        finally:
            os.close(descriptor)
        if names != ["child"]:
            return "listing a directory descriptor does not return its entries"
    except OSError as error:
        return f"descriptor-relative primitives fail here (errno {error.errno})"
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return None


def hardlink_skip_reason(base: Path) -> str | None:
    scratch = _scratch(base, "hardlink")
    try:
        source = scratch / "source"
        source.write_bytes(b"probe")
        target = scratch / "target"
        os.link(source, target)
        if not os.path.samefile(source, target):
            return "the filesystem does not preserve hard-link identity"
    except OSError as error:
        return f"hard links cannot be created here (errno {error.errno})"
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return None


def permission_denial_skip_reason(base: Path) -> str | None:
    """Whether removing permissions makes a directory unlistable for this process."""
    scratch = _scratch(base, "permission")
    locked = scratch / "locked"
    locked.mkdir()
    try:
        os.chmod(locked, 0)
        try:
            os.listdir(locked)
        except PermissionError:
            return None
        return "removing permissions does not prevent listing (privileged user or ACL platform)"
    finally:
        os.chmod(locked, stat.S_IRWXU)
        shutil.rmtree(scratch, ignore_errors=True)


def case_sensitive(base: Path) -> bool:
    scratch = _scratch(base, "case")
    try:
        (scratch / "name").write_text("x", encoding="utf-8")
        return not (scratch / "NAME").exists()
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def name_skip_reason(base: Path, name: str) -> str | None:
    """Whether a file named ``name`` can be created and is listed under the same name."""
    scratch = _scratch(base, "name")
    try:
        try:
            (scratch / name).write_bytes(b"x")
        except (OSError, UnicodeError, ValueError) as error:
            return f"the file system rejects the name {name!a} ({type(error).__name__})"
        if os.listdir(scratch) != [name]:
            return f"the file system does not preserve the name {name!a}"
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return None


DESCRIPTOR_DIRECTORY = "/dev/fd"


def descriptor_count_skip_reason(base: Path) -> str | None:
    """Whether listing ``/dev/fd`` counts this process's open descriptors: one more while a
    probe file is open, the same number again once it is closed."""
    try:
        before = len(os.listdir(DESCRIPTOR_DIRECTORY))
    except OSError as error:
        return (
            f"{DESCRIPTOR_DIRECTORY} cannot be listed to count open descriptors "
            f"({type(error).__name__})"
        )
    scratch = _scratch(base, "descriptor-count")
    try:
        (scratch / "probe").write_bytes(b"x")
        descriptor = os.open(scratch / "probe", os.O_RDONLY)
        try:
            during = len(os.listdir(DESCRIPTOR_DIRECTORY))
        finally:
            os.close(descriptor)
        after = len(os.listdir(DESCRIPTOR_DIRECTORY))
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    if (during, after) != (before + 1, before):
        return f"{DESCRIPTOR_DIRECTORY} does not track this process's open descriptors"
    return None


def require(reason: str | None) -> None:
    if reason is not None:
        pytest.skip(reason)
