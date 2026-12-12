"""Path primitives: relative paths, display escaping and target/output validation.

See SPECIFICATION.md Sections 5.1, 5.9 and 8.3. Absolute paths produced here (``ScanRoot.path``
and the return value of :func:`validate_output_path`) are for file-system access only and must
never be written to a report.
"""

import errno
import os
import stat
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from repoaudit.errors import ErrorCode, InputError, OperationalError

_INVISIBLE_CODE_POINTS = frozenset(
    {
        0x061C,  # ARABIC LETTER MARK
        0x200B,  # ZERO WIDTH SPACE
        0x200C,  # ZERO WIDTH NON-JOINER
        0x200D,  # ZERO WIDTH JOINER
        0x200E,  # LEFT-TO-RIGHT MARK
        0x200F,  # RIGHT-TO-LEFT MARK
        0x2028,  # LINE SEPARATOR
        0x2029,  # PARAGRAPH SEPARATOR
        *range(0x202A, 0x202F),  # bidirectional embeddings and overrides
        *range(0x2066, 0x206A),  # bidirectional isolates
        0xFEFF,  # ZERO WIDTH NO-BREAK SPACE (byte-order mark)
    }
)
_SURROGATE_ESCAPES = range(0xDC80, 0xDD00)
_SURROGATES = range(0xD800, 0xE000)
_REPARSE_ATTRIBUTE = 0x400
_OFFLINE_ATTRIBUTES = 0x1000 | 0x40000 | 0x400000
_WINDOWS_LINK_TAGS = (0xA0000003, 0xA000000C)
_DEVICE_NAMES = frozenset(
    (
        "CON",
        "PRN",
        "AUX",
        "NUL",
        "CONIN$",
        "CONOUT$",
        *(f"{prefix}{suffix}" for prefix in ("COM", "LPT") for suffix in "0123456789¹²³"),
    )
)


def escape_text(text: str, *, escape_backslash: bool = True) -> str:
    """Return ``text`` with characters that could deceive a reader made visible.

    Undecodable bytes (surrogate escapes U+DC80-U+DCFF) become ``\\xNN``; other surrogates,
    C0 and C1 control characters, DEL, bidirectional controls, invisible separators and every
    other character for which ``str.isprintable`` is false become ``\\uXXXX`` (or
    ``\\UXXXXXXXX`` above U+FFFF). Backslashes are doubled when ``escape_backslash`` is
    true, which makes the escaping unambiguous.
    """
    pieces: list[str] = []
    for character in text:
        code_point = ord(character)
        if character == "\\" and escape_backslash:
            pieces.append("\\\\")
        elif code_point in _SURROGATE_ESCAPES:
            pieces.append(f"\\x{code_point - 0xDC00:02X}")
        elif (
            code_point < 0x20
            or 0x7F <= code_point <= 0x9F
            or code_point in _SURROGATES
            or code_point in _INVISIBLE_CODE_POINTS
            or not character.isprintable()
        ):
            # Every other non-printable character (format, separator other than the ASCII
            # space, private-use and unassigned code points) is escaped too, so a display
            # string is always printable (SPECIFICATION.md Section 5.9).
            if code_point > 0xFFFF:
                pieces.append(f"\\U{code_point:08X}")
            else:
                pieces.append(f"\\u{code_point:04X}")
        else:
            pieces.append(character)
    return "".join(pieces)


def normalize_name(name: str) -> str:
    """Return the NFC normalization of a single path component."""
    return unicodedata.normalize("NFC", name)


def name_key(name: str) -> str:
    """Return the platform-independent key used for case-insensitive name matching."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", name).casefold())


@dataclass(frozen=True, slots=True, order=True)
class RelPath:
    """A root-relative path as a tuple of NFC-normalized components.

    The empty tuple denotes the root. Ordering compares components by Unicode code point,
    which is identical on every platform.
    """

    parts: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.parts, tuple):
            raise TypeError("parts must be a tuple of str")
        for part in self.parts:
            if not isinstance(part, str):
                raise TypeError("every path component must be a str")
            if part in {"", ".", ".."}:
                raise ValueError("path components must not be empty, '.' or '..'")
            if "/" in part or "\x00" in part:
                raise ValueError("path components must not contain '/' or NUL")
            if normalize_name(part) != part:
                raise ValueError("path components must be NFC-normalized")

    @classmethod
    def from_names(cls, names: Iterable[str]) -> "RelPath":
        """Build a path from raw names, normalizing each component to NFC."""
        return cls(tuple(normalize_name(name) for name in names))

    def child(self, name: str) -> "RelPath":
        """Return the path of the entry ``name`` inside this directory."""
        return RelPath((*self.parts, normalize_name(name)))

    @property
    def is_root(self) -> bool:
        return not self.parts

    @property
    def depth(self) -> int:
        """Number of components; the root has depth 0."""
        return len(self.parts)

    @property
    def name(self) -> str:
        if not self.parts:
            raise ValueError("the root has no name")
        return self.parts[-1]

    @property
    def parent(self) -> "RelPath":
        if not self.parts:
            raise ValueError("the root has no parent")
        return RelPath(self.parts[:-1])

    def display(self) -> str:
        """Return the canonical display form (``.`` for the root, ``/`` separators)."""
        if not self.parts:
            return "."
        return "/".join(escape_text(part) for part in self.parts)

    def __str__(self) -> str:
        return self.display()


@dataclass(frozen=True, slots=True)
class ScanRoot:
    """A validated scan target. ``path`` is absolute and must never appear in a report."""

    path: str = field(repr=False)
    name: str
    identity: tuple[int, int] = field(repr=False)


@dataclass(frozen=True, slots=True)
class OutputPath:
    """Resolved destination and the identities observed before scanning."""

    requested: str = field(repr=False)
    path: str = field(repr=False)
    parent_ids: tuple[tuple[int, int], ...] = field(repr=False)
    file_signature: tuple[int, int, int, int] | None = field(repr=False)

    @property
    def parent_identity(self) -> tuple[int, int]:
        return self.parent_ids[-1]


def _errno_names() -> dict[int, str]:
    """Map each errno value to one platform-independent symbolic name.

    Several names can share a value (for example ``EDEADLK`` and ``EDEADLOCK``, or on Windows
    ``ELOOP`` and the Winsock alias ``WSAELOOP``). The lexicographically smallest name
    without the ``WSA`` prefix is used, so a given error has the same name on every platform.
    """
    names: dict[int, str] = {}
    for name in dir(errno):
        value = getattr(errno, name)
        if not name.startswith("E") or not name.isupper() or type(value) is not int:
            continue
        if value not in names or name < names[value]:
            names[value] = name
    for value, name in errno.errorcode.items():
        names.setdefault(value, name)
    return names


_ERRNO_NAMES = _errno_names()


def errno_name(error: OSError) -> str:
    """Return the symbolic errno name of ``error`` (never a localized message)."""
    if error.errno is None:
        return "UNKNOWN"
    return _ERRNO_NAMES.get(error.errno, "UNKNOWN")


def display_argument(value: str) -> str:
    """Escape a user-supplied path for an error message, keeping its separators readable."""
    return escape_text(value, escape_backslash=False)


def validate_root(path: str) -> ScanRoot:
    """Validate the ``PATH`` argument (SPECIFICATION.md Section 5.1)."""
    if not isinstance(path, str):
        raise TypeError("path must be a str")
    shown = display_argument(path)
    if not path:
        raise InputError(ErrorCode.PATH_NOT_FOUND, "the target path is empty")
    try:
        resolved = os.path.realpath(path, strict=True)
    except (FileNotFoundError, NotADirectoryError):
        raise InputError(ErrorCode.PATH_NOT_FOUND, f"'{shown}' does not exist") from None
    except OSError as error:
        raise OperationalError(
            ErrorCode.PATH_NOT_ACCESSIBLE, f"'{shown}' cannot be resolved ({errno_name(error)})"
        ) from None
    try:
        status = os.stat(resolved)
    except OSError as error:
        raise OperationalError(
            ErrorCode.PATH_NOT_ACCESSIBLE, f"'{shown}' cannot be inspected ({errno_name(error)})"
        ) from None
    if not stat.S_ISDIR(status.st_mode):
        raise InputError(ErrorCode.PATH_NOT_DIRECTORY, f"'{shown}' is not a directory")
    try:
        with os.scandir(resolved):
            pass
    except OSError as error:
        raise OperationalError(
            ErrorCode.PATH_NOT_ACCESSIBLE, f"'{shown}' cannot be listed ({errno_name(error)})"
        ) from None
    name = os.path.basename(os.path.normpath(resolved)) or "."
    return ScanRoot(path=resolved, name=name, identity=(status.st_dev, status.st_ino))


def _is_lexically_inside(candidate: str, root: str) -> bool:
    normalized_root = os.path.normcase(root)
    try:
        common = os.path.commonpath([normalized_root, os.path.normcase(candidate)])
    except ValueError:  # different drives on Windows
        return False
    return common == normalized_root


def _output_status(path: str) -> os.stat_result | None:
    """Read path-entry metadata without following its final component."""
    try:
        return os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError as error:
        raise OperationalError(
            ErrorCode.OUTPUT_NOT_ACCESSIBLE,
            f"the report destination cannot be inspected ({errno_name(error)})",
        ) from None


def _reject_special_output() -> None:
    raise InputError(ErrorCode.OUTPUT_NOT_ACCESSIBLE, "the report destination has an unsafe type")


def _plain_output_entry(status: os.stat_result) -> bool:
    return not stat.S_ISLNK(status.st_mode) and not (
        getattr(status, "st_file_attributes", 0) & (_REPARSE_ATTRIBUTE | _OFFLINE_ATTRIBUTES)
    )


def _windows_output_preflight(requested: str) -> str:
    """Resolve supported Windows link names without opening their targets to classify them."""
    path = Path(os.path.abspath(requested))
    for _ in range(64):
        drive = path.drive.casefold()
        if drive.startswith("\\\\.\\") or (
            drive.startswith("\\\\?\\")
            and not (drive.startswith("\\\\?\\unc\\") or (len(drive) == 6 and drive.endswith(":")))
        ):
            _reject_special_output()
        for component in path.parts[1:]:
            if (
                any(character in '<>:"|?*' or ord(character) < 32 for character in component)
                or component.endswith((" ", "."))
                or component.split(".", 1)[0].rstrip().upper() in _DEVICE_NAMES
            ):
                _reject_special_output()
        for entry in (*reversed(path.parents), path):
            status = _output_status(str(entry))
            if status is None:
                return str(path)
            attributes = getattr(status, "st_file_attributes", 0)
            if attributes & _OFFLINE_ATTRIBUTES:
                _reject_special_output()
            if (
                stat.S_ISLNK(status.st_mode)
                or getattr(status, "st_reparse_tag", 0) in _WINDOWS_LINK_TAGS
            ):
                target = entry.parent / os.readlink(entry)
                path = Path(os.path.abspath(target / path.relative_to(entry)))
                break
            if not _plain_output_entry(status):
                _reject_special_output()
        else:
            return str(path)
    raise InputError(ErrorCode.OUTPUT_NOT_ACCESSIBLE, "the report destination has too many links")


def _inside_output() -> InputError:
    return InputError(
        ErrorCode.OUTPUT_INSIDE_ROOT,
        "the report destination is inside the scanned directory",
    )


def output_parent_ids(directory: Path, root: ScanRoot) -> tuple[tuple[int, int], ...]:
    """Check every component of a resolved output directory, starting at its anchor."""
    if _is_lexically_inside(str(directory), root.path):
        raise _inside_output()
    parents = []
    for parent in (*reversed(directory.parents), directory):
        status = _output_status(str(parent))
        if status is None:
            raise InputError(ErrorCode.OUTPUT_PARENT_MISSING, "the report parent does not exist")
        if not _plain_output_entry(status):
            _reject_special_output()
        if not stat.S_ISDIR(status.st_mode):
            raise InputError(
                ErrorCode.OUTPUT_PARENT_MISSING, "the report parent is not a directory"
            )
        identity = (status.st_dev, status.st_ino)
        if identity == root.identity:
            raise _inside_output()
        parents.append(identity)
    return tuple(parents)


def validate_output_path(output: str, root: ScanRoot) -> OutputPath:
    """Resolve an external, regular-file destination and record its validation metadata."""
    if not isinstance(output, str):
        raise TypeError("output must be a str")
    if not output:
        raise InputError(ErrorCode.INVALID_ARGUMENT, "the output path is empty")
    if "\x00" in output:
        _reject_special_output()
    try:
        path = _windows_output_preflight(output) if os.name == "nt" else output
        resolved = os.path.realpath(path)
    except OSError as error:
        raise OperationalError(
            ErrorCode.OUTPUT_NOT_ACCESSIBLE,
            f"the report destination cannot be resolved ({errno_name(error)})",
        ) from None
    if _is_lexically_inside(resolved, root.path):
        raise _inside_output()
    parents = output_parent_ids(Path(resolved).parent, root)
    status = _output_status(resolved)
    signature = None
    if status is not None:
        if not _plain_output_entry(status):
            _reject_special_output()
        if stat.S_ISDIR(status.st_mode):
            raise InputError(ErrorCode.OUTPUT_IS_DIRECTORY, "the report destination is a directory")
        if not stat.S_ISREG(status.st_mode):
            _reject_special_output()
        signature = (status.st_dev, status.st_ino, status.st_size, status.st_mtime_ns)
    return OutputPath(output, resolved, parents, signature)
