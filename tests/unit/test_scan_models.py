"""Invariants of the scan and read models (T-MOD-003)."""

import dataclasses

import pytest

from repoaudit.models import (
    Classification,
    Content,
    Diagnostic,
    DiagnosticCode,
    Encoding,
    Entry,
    EntryKind,
    Exclusion,
    ExclusionGroup,
    FileRead,
    Inventory,
    ReadStatistics,
    ScanStatistics,
    Skip,
    SkipReason,
)
from repoaudit.paths import RelPath, ScanRoot

pytestmark = pytest.mark.trace("T-MOD-003")

ROOT = ScanRoot(path="/absolute/secret/location", name="repo", identity=(1, 1))


def p(*parts: str) -> RelPath:
    return RelPath(parts)


def file_entry(*parts: str, size: int = 1) -> Entry:
    return Entry(p(*parts), EntryKind.FILE, parts[-1], size=size, identity=(1, 2), mtime_ns=5)


def dir_entry(*parts: str) -> Entry:
    return Entry(p(*parts), EntryKind.DIRECTORY, parts[-1], identity=(1, 3))


def inventory(**overrides: object) -> Inventory:
    values: dict[str, object] = {
        "root": ROOT,
        "vcs": None,
        "entries": (dir_entry("a"), file_entry("a", "x.txt"), file_entry("b.txt")),
        "excluded": (),
        "skips": (),
        "incomplete_directories": (),
        "statistics": ScanStatistics(),
    }
    values.update(overrides)
    return Inventory(**values)  # type: ignore[arg-type]


# --- Entry ---------------------------------------------------------------------------------


def test_entry_kinds_are_the_specified_literals() -> None:
    assert [kind.value for kind in EntryKind] == [
        "file", "directory", "link", "special", "offline", "reparse_point",
    ]  # fmt: skip
    assert [group.value for group in ExclusionGroup] == [
        "version_control", "virtual_environment", "dependencies", "caches", "generated_artifacts",
    ]  # fmt: skip


@pytest.mark.parametrize(
    "kwargs",
    [
        {"size": None},
        {"size": -1},
        {"size": True},
        {"identity": None},
        {"identity": (1,)},
        {"identity": (1, -2)},
        {"identity": [1, 2]},
        {"mtime_ns": None},
        {"mtime_ns": 1.5},
    ],
)
def test_file_entry_requires_metadata(kwargs: dict) -> None:
    values = {"size": 1, "identity": (1, 2), "mtime_ns": 3, **kwargs}
    with pytest.raises((TypeError, ValueError)):
        Entry(p("f"), EntryKind.FILE, "f", **values)


@pytest.mark.parametrize(
    "kind", [EntryKind.LINK, EntryKind.SPECIAL, EntryKind.OFFLINE, EntryKind.REPARSE_POINT]
)
def test_unopened_entries_have_no_metadata(kind: EntryKind) -> None:
    Entry(p("x"), kind, "x")
    with pytest.raises(ValueError, match="no size"):
        Entry(p("x"), kind, "x", identity=(1, 2))
    with pytest.raises(ValueError, match="no size"):
        Entry(p("x"), kind, "x", size=1)


def test_entry_raw_name_must_match_the_path() -> None:
    Entry(p("é"), EntryKind.LINK, "é")  # raw NFD name of an NFC path
    with pytest.raises(ValueError, match="raw_name"):
        Entry(p("a"), EntryKind.LINK, "b")
    with pytest.raises(ValueError, match="root"):
        Entry(RelPath(), EntryKind.DIRECTORY, "", identity=(1, 1))


def test_entry_repr_hides_identity_and_raw_name() -> None:
    text = repr(file_entry("f.txt"))
    assert "identity" not in text
    assert "raw_name" not in text
    assert "mtime" not in text


# --- Skip, Exclusion, Diagnostic, statistics ------------------------------------------------


@pytest.mark.parametrize("detail", ["Odmowa dostępu", "eacces", "", "E" * 40, "EACCES "])
def test_skip_details_must_be_symbolic_codes(detail: str) -> None:
    with pytest.raises(ValueError, match="detail"):
        Skip(p("x"), SkipReason.IO_ERROR, detail)
    Skip(p("x"), SkipReason.IO_ERROR, "EIO")
    Skip(RelPath(), SkipReason.ENTRY_LIMIT)


def test_small_models_validate_types() -> None:
    with pytest.raises(TypeError):
        Skip(p("x"), "io_error")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="root"):
        Exclusion(RelPath(), ExclusionGroup.CACHES)
    with pytest.raises(TypeError):
        Diagnostic("unsupported_encoding", p("x"))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="at least 0"):
        ScanStatistics(entries_examined=-1)
    with pytest.raises(TypeError):
        ReadStatistics(bytes_read=True)


# --- Inventory ------------------------------------------------------------------------------


def test_inventory_is_immutable_and_hides_the_absolute_root() -> None:
    value = inventory()
    with pytest.raises(dataclasses.FrozenInstanceError):
        value.vcs = "git"  # type: ignore[misc]
    with pytest.raises(TypeError):
        value._index[p("b.txt")] = file_entry("b.txt")  # type: ignore[index]
    assert "/absolute/secret/location" not in repr(value)
    assert value.entry(p("a", "x.txt")) == file_entry("a", "x.txt")
    assert value.entry(p("missing")) is None
    assert value.complete


def test_entries_must_be_sorted_unique_and_have_directory_parents() -> None:
    with pytest.raises(ValueError, match="sorted"):
        inventory(entries=(file_entry("b.txt"), dir_entry("a")))
    with pytest.raises(ValueError, match="sorted"):
        inventory(entries=(file_entry("b.txt"), file_entry("b.txt")))
    with pytest.raises(ValueError, match="parent"):
        inventory(entries=(file_entry("a", "x.txt"),))
    with pytest.raises(ValueError, match="parent"):
        inventory(entries=(file_entry("a"), file_entry("a", "x.txt")))
    with pytest.raises(TypeError):
        inventory(entries=[file_entry("b.txt")])


def test_exclusions_need_a_directory_entry_and_an_excluded_skip() -> None:
    excluded = (Exclusion(p("a"), ExclusionGroup.CACHES),)
    inventory(
        entries=(dir_entry("a"),),
        excluded=excluded,
        skips=(Skip(p("a"), SkipReason.EXCLUDED),),
    )
    with pytest.raises(ValueError, match="excluded"):
        inventory(entries=(dir_entry("a"),), excluded=excluded)
    with pytest.raises(ValueError, match="excluded path"):
        inventory(
            entries=(file_entry("b.txt"),), excluded=(Exclusion(p("b.txt"), ExclusionGroup.CACHES),)
        )


def test_skips_are_sorted_by_path_then_reason() -> None:
    ordered = (Skip(p("a"), SkipReason.LINK_NOT_FOLLOWED), Skip(p("a"), SkipReason.IO_ERROR))
    inventory(entries=(file_entry("b.txt"),), skips=ordered, incomplete_directories=(RelPath(),))
    with pytest.raises(ValueError, match="sorted"):
        inventory(entries=(file_entry("b.txt"),), skips=ordered[::-1])


def test_incomplete_directories_need_a_gap() -> None:
    with pytest.raises(ValueError, match="gap"):
        inventory(incomplete_directories=(p("a"),))
    with pytest.raises(ValueError, match="directory-like"):
        inventory(
            incomplete_directories=(p("b.txt"),), skips=(Skip(p("b.txt"), SkipReason.IO_ERROR),)
        )
    value = inventory(
        incomplete_directories=(p("a"),),
        skips=(Skip(p("a"), SkipReason.PERMISSION_DENIED, "EACCES"),),
    )
    assert not value.complete
    assert value.incomplete_reasons == (SkipReason.PERMISSION_DENIED,)


def test_missing_evidence_never_looks_like_a_complete_empty_scan() -> None:
    empty_but_incomplete = inventory(
        entries=(), skips=(Skip(RelPath(), SkipReason.PERMISSION_DENIED, "EACCES"),),
        incomplete_directories=(RelPath(),),
    )  # fmt: skip
    assert empty_but_incomplete.entries == ()
    assert not empty_but_incomplete.complete
    policy_only = inventory(
        entries=(Entry(p("l"), EntryKind.LINK, "l"),),
        skips=(Skip(p("l"), SkipReason.LINK_NOT_FOLLOWED),),
    )
    assert policy_only.complete


def test_vcs_must_match_a_root_git_entry() -> None:
    git = Entry(p(".git"), EntryKind.FILE, ".git", size=1, identity=(1, 9), mtime_ns=1)
    inventory(entries=(git,), vcs="git")
    with pytest.raises(ValueError, match="vcs"):
        inventory(entries=(git,), vcs=None)
    with pytest.raises(ValueError, match="vcs"):
        inventory(vcs="git")
    with pytest.raises(ValueError, match="vcs"):
        inventory(entries=(git,), vcs="hg")


# --- Content and FileRead ---------------------------------------------------------------------


def test_content_is_opaque_and_immutable() -> None:
    content = Content(b"payload", Encoding.UTF_8)
    assert repr(content) == "<Content: 7 bytes, utf-8>"
    assert str(content) == repr(content)
    assert content.text() == "payload"
    with pytest.raises(AttributeError):
        content._data = b"x"  # type: ignore[misc]
    with pytest.raises(AttributeError):
        del content._data
    with pytest.raises(TypeError):
        Content("text", Encoding.UTF_8)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        Content(bytearray(b"x"), Encoding.UTF_8)  # type: ignore[arg-type]


def text_read(**overrides: object) -> FileRead:
    content = Content(b"ab\n", Encoding.UTF_8)
    values: dict[str, object] = {
        "path": p("f"),
        "classification": Classification.TEXT,
        "bytes_read": 3,
        "encoding": Encoding.UTF_8,
        "line_count": 1,
        "content": content,
    }
    values.update(overrides)
    return FileRead(**values)  # type: ignore[arg-type]


def test_text_read_invariants() -> None:
    result = text_read()
    assert result.fully_read
    assert result.skip is None
    assert "content" not in repr(result)
    with pytest.raises(ValueError, match="match"):
        text_read(bytes_read=4)
    with pytest.raises(ValueError, match="match"):
        text_read(encoding=Encoding.UTF_16)
    with pytest.raises(TypeError):
        text_read(content=None)
    with pytest.raises(TypeError):
        text_read(line_count=None)
    with pytest.raises(ValueError, match="skip"):
        text_read(skip_reason=SkipReason.IO_ERROR)


@pytest.mark.parametrize(
    ("classification", "reason", "valid"),
    [
        (Classification.BINARY, None, True),
        (Classification.BINARY, SkipReason.OVERSIZED_BINARY, True),
        (Classification.BINARY, SkipReason.IO_ERROR, False),
        (Classification.UNREAD, None, False),
        (Classification.UNREAD, SkipReason.OVERSIZED_BINARY, False),
        (Classification.UNREAD, SkipReason.LINK_NOT_FOLLOWED, False),
        (Classification.UNREAD, SkipReason.FILE_TOO_LARGE, True),
        (Classification.UNREAD, SkipReason.CHANGED_DURING_SCAN, True),
        (Classification.UNREAD, SkipReason.OFFLINE_FILE, True),
    ],
)
def test_non_text_reads(
    classification: Classification, reason: SkipReason | None, valid: bool
) -> None:
    def build() -> FileRead:
        return FileRead(p("f"), classification, 2, skip_reason=reason)

    if valid:
        result = build()
        assert result.fully_read is (reason is None)
        assert result.content is None
    else:
        with pytest.raises(ValueError, match="skip reason"):
            build()


def test_unread_results_carry_no_text_and_budget_refusals_read_nothing() -> None:
    with pytest.raises(ValueError, match="text attributes"):
        FileRead(
            p("f"),
            Classification.UNREAD,
            0,
            encoding=Encoding.UTF_8,
            skip_reason=SkipReason.IO_ERROR,
        )
    with pytest.raises(ValueError, match="budget"):
        FileRead(p("f"), Classification.UNREAD, 5, skip_reason=SkipReason.READ_BUDGET_EXHAUSTED)
    with pytest.raises(ValueError, match="detail requires"):
        FileRead(p("f"), Classification.BINARY, 1, skip_detail="EIO")
    refused = FileRead(
        p("f"),
        Classification.UNREAD,
        0,
        skip_reason=SkipReason.PERMISSION_DENIED,
        skip_detail="EACCES",
    )
    assert refused.skip == Skip(p("f"), SkipReason.PERMISSION_DENIED, "EACCES")
    assert refused.skip.reason.is_gap


def test_unsupported_encoding_yields_a_diagnostic() -> None:
    content = Content(b"\xe9", Encoding.UNSUPPORTED)
    result = text_read(bytes_read=1, encoding=Encoding.UNSUPPORTED, content=content)
    assert result.diagnostic == Diagnostic(DiagnosticCode.UNSUPPORTED_ENCODING, p("f"))
