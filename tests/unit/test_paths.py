"""Tests for path primitives (T-PTH-001 to T-PTH-004, T-SCN-009)."""

import errno
import os
from pathlib import Path

import pytest

from repoaudit.errors import ErrorCode, InputError, OperationalError, RepoAuditError
from repoaudit.paths import (
    RelPath,
    display_argument,
    errno_name,
    escape_text,
    name_key,
    normalize_name,
    validate_root,
)

# --- RelPath and display form (T-PTH-001) ---------------------------------------------------


@pytest.mark.trace("T-PTH-001")
def test_root_is_displayed_as_dot() -> None:
    root = RelPath()
    assert root.is_root
    assert root.depth == 0
    assert root.display() == "."
    assert str(root) == "."
    with pytest.raises(ValueError, match="root"):
        _ = root.name
    with pytest.raises(ValueError, match="root"):
        _ = root.parent


@pytest.mark.trace("T-PTH-001")
def test_display_joins_components_with_forward_slashes() -> None:
    path = RelPath.from_names(["src", "pkg", "module.py"])
    assert path.display() == "src/pkg/module.py"
    assert path.depth == 3
    assert path.name == "module.py"
    assert path.parent == RelPath(("src", "pkg"))
    assert RelPath().child("docs").child("index.md").display() == "docs/index.md"


@pytest.mark.trace("T-PTH-001")
@pytest.mark.parametrize(
    "parts",
    [
        ("",),
        (".",),
        ("..",),
        ("a/b",),
        ("/",),
        ("a\x00b",),
        ("src", ""),
        ("e\u0301",),  # not NFC
    ],
)
def test_invalid_components_are_rejected(parts: tuple[str, ...]) -> None:
    with pytest.raises(ValueError, match="component"):
        RelPath(parts)


@pytest.mark.trace("T-PTH-001")
def test_parts_must_be_a_tuple_of_strings() -> None:
    with pytest.raises(TypeError):
        RelPath(["src"])  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        RelPath((b"src",))  # type: ignore[arg-type]


@pytest.mark.trace("T-PTH-001")
def test_backslash_is_part_of_a_name_and_never_a_separator() -> None:
    path = RelPath(("dir\\name",))
    assert path.depth == 1
    assert path.display() == "dir\\\\name"


# --- Normalization and ordering (T-PTH-002) -------------------------------------------------


@pytest.mark.trace("T-PTH-002")
def test_names_are_normalized_to_nfc() -> None:
    decomposed = "Cafe\u0301"
    assert normalize_name(decomposed) == "Caf\u00e9"
    assert RelPath.from_names([decomposed]) == RelPath(("Caf\u00e9",))
    assert RelPath().child(decomposed) == RelPath(("Caf\u00e9",))


@pytest.mark.trace("T-PTH-002")
def test_sort_key_is_code_point_order_of_component_tuples() -> None:
    paths = [
        RelPath(("b",)),
        RelPath(("a.txt",)),
        RelPath(("a", "z")),
        RelPath(("B",)),
        RelPath(("\u00e9",)),
        RelPath(()),
        RelPath(("a",)),
        RelPath(("a-b",)),
    ]
    assert [path.display() for path in sorted(paths)] == [
        ".",
        "B",
        "a",
        "a/z",
        "a-b",
        "a.txt",
        "b",
        "\u00e9",
    ]


@pytest.mark.trace("T-PTH-002")
def test_paths_are_hashable_and_immutable() -> None:
    assert len({RelPath(("a",)), RelPath.from_names(["a"])}) == 1
    with pytest.raises(AttributeError):
        RelPath(("a",)).parts = ()  # type: ignore[misc]


# --- Escaping (T-PTH-003) -------------------------------------------------------------------


@pytest.mark.trace("T-PTH-003")
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("plain.txt", "plain.txt"),
        ("back\\slash", "back\\\\slash"),
        ("bad\udcffbyte", "bad\\xFFbyte"),
        ("bad\udc80byte", "bad\\x80byte"),
        ("lone\ud800", "lone\\uD800"),
        ("lone\udd00", "lone\\uDD00"),
        ("tab\tname", "tab\\u0009name"),
        ("new\nline", "new\\u000Aline"),
        ("esc\x1b[31m", "esc\\u001B[31m"),
        ("del\x7f", "del\\u007F"),
        ("c1\x85", "c1\\u0085"),
        ("evil\u202etxt.exe", "evil\\u202Etxt.exe"),
        ("iso\u2066late", "iso\\u2066late"),
        ("zero\u200bwidth", "zero\\u200Bwidth"),
        ("bom\ufeff", "bom\\uFEFF"),
        ("caf\u00e9 \u65e5\u672c", "caf\u00e9 \u65e5\u672c"),
    ],
)
def test_escape_text(raw: str, expected: str) -> None:
    assert escape_text(raw) == expected


@pytest.mark.trace("T-PTH-003")
def test_display_escapes_each_component() -> None:
    assert RelPath(("a\nb", "c\\d")).display() == "a\\u000Ab/c\\\\d"


@pytest.mark.trace("T-PTH-003")
def test_display_argument_keeps_separators_readable() -> None:
    assert display_argument("C:\\repo\\x\u202e") == "C:\\repo\\x\\u202E"
    assert display_argument("../out.md") == "../out.md"


# --- Case-insensitive name matching (T-PTH-004) ---------------------------------------------


@pytest.mark.trace("T-PTH-004")
@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("README.md", "readme.MD"),
        ("Stra\u00dfe", "STRASSE"),
        ("\u212aelvin", "kelvin"),  # KELVIN SIGN
        ("Cafe\u0301", "CAF\u00c9"),
        ("\u03a3\u0399\u03a3", "\u03c3\u03b9\u03c2"),  # Greek final sigma
    ],
)
def test_name_key_matches_case_insensitively(left: str, right: str) -> None:
    assert name_key(left) == name_key(right)


@pytest.mark.trace("T-PTH-004")
@pytest.mark.parametrize(
    ("left", "right"),
    [("readme.md", "readme.mdx"), ("license", "licence"), ("\u0130", "i")],
)
def test_name_key_distinguishes_different_names(left: str, right: str) -> None:
    assert name_key(left) != name_key(right)


# --- Root validation (T-SCN-009) ------------------------------------------------------------


def _expect_error(path: str, code: ErrorCode, error_type: type[RepoAuditError]) -> RepoAuditError:
    with pytest.raises(error_type) as caught:
        validate_root(path)
    assert caught.value.code is code
    return caught.value


@pytest.mark.trace("T-SCN-009")
def test_valid_root(tmp_path: Path) -> None:
    target = tmp_path / "project"
    target.mkdir()
    root = validate_root(str(target))
    assert root.name == "project"
    assert os.path.isabs(root.path)
    status = os.lstat(root.path)
    assert root.identity == (status.st_dev, status.st_ino)
    assert root.identity != (0, 0)
    assert root.path not in repr(root)


@pytest.mark.trace("T-SCN-009")
def test_relative_dot_root_has_a_plain_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "work dir"
    target.mkdir()
    monkeypatch.chdir(target)
    root = validate_root(".")
    assert root.name == "work dir"
    assert not os.path.isabs(root.name)
    assert os.sep not in root.name
    assert "/" not in root.name


@pytest.mark.trace("T-SCN-009")
def test_file_system_root_name_is_dot() -> None:
    root = validate_root(os.path.abspath(os.sep))
    assert root.name == "."


@pytest.mark.trace("T-SCN-009")
def test_missing_root(tmp_path: Path) -> None:
    error = _expect_error(str(tmp_path / "missing"), ErrorCode.PATH_NOT_FOUND, InputError)
    assert str(tmp_path) in error.message  # the user's own argument is echoed, escaped


@pytest.mark.trace("T-SCN-009")
def test_empty_root_argument() -> None:
    _expect_error("", ErrorCode.PATH_NOT_FOUND, InputError)


@pytest.mark.trace("T-SCN-009")
def test_root_is_a_file(tmp_path: Path) -> None:
    file_path = tmp_path / "file.txt"
    file_path.write_text("x", encoding="utf-8")
    _expect_error(str(file_path), ErrorCode.PATH_NOT_DIRECTORY, InputError)


@pytest.mark.trace("T-SCN-009")
def test_root_below_a_file(tmp_path: Path) -> None:
    file_path = tmp_path / "file.txt"
    file_path.write_text("x", encoding="utf-8")
    _expect_error(str(file_path / "child"), ErrorCode.PATH_NOT_FOUND, InputError)


@pytest.mark.trace("T-SCN-009")
def test_unlistable_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "locked"
    target.mkdir()
    real_scandir = os.scandir
    resolved = os.path.realpath(target)

    def denying_scandir(path: object = ".") -> object:
        if os.fspath(path) == resolved:  # type: ignore[arg-type]
            raise PermissionError(errno.EACCES, "localized text that must not be shown")
        return real_scandir(path)  # type: ignore[arg-type]

    monkeypatch.setattr(os, "scandir", denying_scandir)
    error = _expect_error(str(target), ErrorCode.PATH_NOT_ACCESSIBLE, OperationalError)
    assert "EACCES" in error.message
    assert "localized" not in error.message


@pytest.mark.trace("T-SCN-009")
def test_unresolvable_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def failing_realpath(path: str, *, strict: bool = False) -> str:
        raise OSError(errno.ELOOP, "too many levels of links")

    monkeypatch.setattr(os.path, "realpath", failing_realpath)
    error = _expect_error(str(tmp_path), ErrorCode.PATH_NOT_ACCESSIBLE, OperationalError)
    assert "ELOOP" in error.message


@pytest.mark.trace("T-SCN-009")
def test_root_argument_with_control_characters_is_escaped(tmp_path: Path) -> None:
    # Windows rejects control characters in names (EINVAL, path_not_accessible); POSIX
    # reports the path as missing. Either way the message must show the escaped form.
    with pytest.raises(RepoAuditError) as caught:
        validate_root(str(tmp_path / "evil\u202e\x1bname"))
    error = caught.value
    assert error.code in {ErrorCode.PATH_NOT_FOUND, ErrorCode.PATH_NOT_ACCESSIBLE}
    assert "\u202e" not in error.message
    assert "\x1b" not in error.message
    assert "evil\\u202E\\u001Bname" in error.message


@pytest.mark.trace("T-SCN-009")
def test_validate_root_requires_a_string() -> None:
    with pytest.raises(TypeError):
        validate_root(Path("."))  # type: ignore[arg-type]


@pytest.mark.trace("T-SCN-012")
def test_errno_name_never_uses_localized_messages() -> None:
    assert errno_name(OSError(errno.EACCES, "Odmowa dost\u0119pu")) == "EACCES"
    assert errno_name(OSError(errno.ENOENT, "x")) == "ENOENT"
    assert errno_name(OSError("no errno")) == "UNKNOWN"
    assert errno_name(OSError(987654, "x")) == "UNKNOWN"


@pytest.mark.trace("T-SCN-012")
@pytest.mark.parametrize(
    ("code", "name"),
    [
        ("ELOOP", "ELOOP"),
        ("ETIMEDOUT", "ETIMEDOUT"),
        ("ESTALE", "ESTALE"),
        ("EDEADLK", "EDEADLK"),
        ("EIO", "EIO"),
    ],
)
def test_errno_names_are_platform_independent(code: str, name: str) -> None:
    """Regression: on Windows the errno table maps some values to Winsock aliases such as
    ``WSAELOOP``; the canonical POSIX name must be used instead."""
    if not hasattr(errno, code):
        pytest.skip(f"errno.{code} is not defined on this platform")
    assert errno_name(OSError(getattr(errno, code), "x")) == name
