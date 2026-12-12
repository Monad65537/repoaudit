"""Immutable domain models (SPECIFICATION.md Sections 4.3, 5.10 and 6).

Every model validates itself at construction, so invalid states cannot be represented.
"""

import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from itertools import pairwise
from types import MappingProxyType
from typing import Final

from repoaudit.paths import RelPath, ScanRoot, name_key, normalize_name


class Status(StrEnum):
    """Outcome of a rule evaluation."""

    PASS = "pass"  # noqa: S105 - a rule status, not a password
    FAIL = "fail"
    INCONCLUSIVE = "inconclusive"


class Severity(StrEnum):
    """Severity of a finding."""

    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Confidence(StrEnum):
    """Whether a rule or finding is a deterministic observation or a heuristic signal."""

    DETERMINISTIC = "deterministic"
    HEURISTIC = "heuristic"


class Archetype(StrEnum):
    """Evaluation archetype of a rule (SPECIFICATION.md Section 6.2)."""

    PRESENCE = "presence"
    ABSENCE = "absence"
    MEASUREMENT = "measurement"


class Basis(StrEnum):
    """The reason a rule result has its status (SPECIFICATION.md Section 6.2)."""

    EVIDENCE_FOUND = "evidence_found"
    NO_VIOLATION = "no_violation"
    WITHIN_THRESHOLD = "within_threshold"
    EVIDENCE_ABSENT = "evidence_absent"
    VIOLATION_FOUND = "violation_found"
    NO_SUBJECT = "no_subject"
    THRESHOLD_NOT_MET = "threshold_not_met"
    PREREQUISITE_FAILED = "prerequisite_failed"
    EVIDENCE_NOT_INSPECTABLE = "evidence_not_inspectable"
    PREREQUISITE_INCONCLUSIVE = "prerequisite_inconclusive"


class CategoryId(StrEnum):
    """Audit categories in report order."""

    DOCUMENTATION = "documentation"
    STRUCTURE = "structure"
    TESTING = "testing"
    CI_CD = "ci_cd"
    SECURITY = "security"
    MAINTAINABILITY = "maintainability"


class SkipReason(StrEnum):
    """Reasons for not traversing or reading an entry (SPECIFICATION.md Section 5.10).

    Members are declared in the order of the specification table, which is also the order
    of ``scan.incomplete_reasons``.
    """

    LINK_NOT_FOLLOWED = "link_not_followed"
    SPECIAL_FILE = "special_file"
    EXCLUDED = "excluded"
    OVERSIZED_BINARY = "oversized_binary"
    OFFLINE_FILE = "offline_file"
    UNSUPPORTED_REPARSE_POINT = "unsupported_reparse_point"
    DEPTH_LIMIT = "depth_limit"
    ENTRY_LIMIT = "entry_limit"
    DIRECTORY_ENTRY_LIMIT = "directory_entry_limit"
    PERMISSION_DENIED = "permission_denied"
    IO_ERROR = "io_error"
    FILE_TOO_LARGE = "file_too_large"
    READ_BUDGET_EXHAUSTED = "read_budget_exhausted"
    CHANGED_DURING_SCAN = "changed_during_scan"
    NAME_COLLISION = "name_collision"

    @property
    def is_gap(self) -> bool:
        """Whether this reason makes the scan incomplete."""
        return self not in _POLICY_SKIP_REASONS


_POLICY_SKIP_REASONS: Final = frozenset(
    {
        SkipReason.LINK_NOT_FOLLOWED,
        SkipReason.SPECIAL_FILE,
        SkipReason.EXCLUDED,
        SkipReason.OVERSIZED_BINARY,
    }
)

RULE_ID_PATTERN: Final = re.compile(r"(?:DOC|STR|TST|CI|SEC|MNT)-[0-9]{3}")
_RULE_PREFIX_PATTERN: Final = re.compile(r"[A-Z]{2,3}")
_CODE_SUFFIX_PATTERN: Final = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_REASON_PATTERN: Final = re.compile(r"[a-z0-9]+(?:_[a-z0-9]+)*")

MAX_TITLE_LENGTH: Final = 80
MAX_METADATA_TEXT_LENGTH: Final = 400


def _require_instance(value: object, expected: type, name: str) -> None:
    if not isinstance(value, expected):
        raise TypeError(f"{name} must be a {expected.__name__}, not {type(value).__name__}")


def _require_int(value: object, name: str, *, minimum: int) -> None:
    if type(value) is not int:
        raise TypeError(f"{name} must be an int, not {type(value).__name__}")
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")


def _require_str(value: object, name: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a str, not {type(value).__name__}")
    return value


def _require_metadata_text(value: object, name: str, *, max_length: int) -> None:
    """Fixed catalog text: printable ASCII, no surrounding whitespace, bounded length."""
    text = _require_str(value, name)
    if not text or text != text.strip():
        raise ValueError(f"{name} must be non-empty without surrounding whitespace")
    if len(text) > max_length:
        raise ValueError(f"{name} must not exceed {max_length} characters")
    if not all(" " <= character <= "~" for character in text):
        raise ValueError(f"{name} must contain printable ASCII characters only")


def _require_message(value: object, name: str) -> None:
    """Generated text: non-empty, single line, printable."""
    text = _require_str(value, name)
    if not text.strip():
        raise ValueError(f"{name} must not be empty")
    if not text.isprintable():
        raise ValueError(f"{name} must not contain control or non-printable characters")


def _require_rule_id(value: object, name: str) -> None:
    if RULE_ID_PATTERN.fullmatch(_require_str(value, name)) is None:
        raise ValueError(f"{name} must match the rule ID format, got {value!r}")


@dataclass(frozen=True, slots=True)
class CategorySpec:
    """Metadata of an audit category."""

    id: CategoryId
    title: str
    max_points: int
    order: int
    rule_prefix: str

    def __post_init__(self) -> None:
        _require_instance(self.id, CategoryId, "id")
        _require_metadata_text(self.title, "title", max_length=MAX_TITLE_LENGTH)
        _require_int(self.max_points, "max_points", minimum=1)
        _require_int(self.order, "order", minimum=1)
        if _RULE_PREFIX_PATTERN.fullmatch(_require_str(self.rule_prefix, "rule_prefix")) is None:
            raise ValueError("rule_prefix must consist of two or three capital letters")


@dataclass(frozen=True, slots=True)
class RuleSpec:
    """Metadata of an audit rule. Evaluation logic is defined separately."""

    id: str
    category: CategoryId
    title: str
    weight: int
    archetype: Archetype
    confidence: Confidence
    severity: Severity
    description: str
    evidence: str
    recommendation: str
    prerequisite: str | None = None

    def __post_init__(self) -> None:
        _require_rule_id(self.id, "id")
        _require_instance(self.category, CategoryId, "category")
        _require_metadata_text(self.title, "title", max_length=MAX_TITLE_LENGTH)
        _require_int(self.weight, "weight", minimum=1)
        _require_instance(self.archetype, Archetype, "archetype")
        _require_instance(self.confidence, Confidence, "confidence")
        _require_instance(self.severity, Severity, "severity")
        for name in ("description", "evidence", "recommendation"):
            _require_metadata_text(getattr(self, name), name, max_length=MAX_METADATA_TEXT_LENGTH)
        if self.prerequisite is not None:
            _require_rule_id(self.prerequisite, "prerequisite")
            if self.prerequisite == self.id:
                raise ValueError("a rule cannot be its own prerequisite")


@dataclass(frozen=True, slots=True)
class Finding:
    """A concrete observation attached to a rule result."""

    rule_id: str
    code: str
    severity: Severity
    confidence: Confidence
    message: str
    path: RelPath | None = None
    line: int | None = None

    def __post_init__(self) -> None:
        _require_rule_id(self.rule_id, "rule_id")
        prefix, separator, suffix = _require_str(self.code, "code").partition(".")
        if (
            prefix != self.rule_id
            or not separator
            or _CODE_SUFFIX_PATTERN.fullmatch(suffix) is None
        ):
            raise ValueError(f"code must have the form '{self.rule_id}.<kebab-case>'")
        _require_instance(self.severity, Severity, "severity")
        _require_instance(self.confidence, Confidence, "confidence")
        _require_message(self.message, "message")
        if self.path is not None:
            _require_instance(self.path, RelPath, "path")
        if self.line is not None:
            _require_int(self.line, "line", minimum=1)
            if self.path is None:
                raise ValueError("a line number requires a path")


_PREREQUISITE_BASES: Final = frozenset({Basis.PREREQUISITE_FAILED, Basis.PREREQUISITE_INCONCLUSIVE})
_INCONCLUSIVE_BASES: Final = frozenset(
    {Basis.EVIDENCE_NOT_INSPECTABLE, Basis.PREREQUISITE_INCONCLUSIVE}
)

ALLOWED_BASES: Final[dict[tuple[Archetype, Status], frozenset[Basis]]] = {
    (Archetype.PRESENCE, Status.PASS): frozenset({Basis.EVIDENCE_FOUND}),
    (Archetype.PRESENCE, Status.FAIL): frozenset(
        {Basis.EVIDENCE_ABSENT, Basis.PREREQUISITE_FAILED}
    ),
    (Archetype.ABSENCE, Status.PASS): frozenset({Basis.NO_VIOLATION}),
    (Archetype.ABSENCE, Status.FAIL): frozenset(
        {Basis.VIOLATION_FOUND, Basis.NO_SUBJECT, Basis.PREREQUISITE_FAILED}
    ),
    (Archetype.MEASUREMENT, Status.PASS): frozenset({Basis.WITHIN_THRESHOLD}),
    (Archetype.MEASUREMENT, Status.FAIL): frozenset(
        {Basis.THRESHOLD_NOT_MET, Basis.NO_SUBJECT, Basis.PREREQUISITE_FAILED}
    ),
    (Archetype.PRESENCE, Status.INCONCLUSIVE): _INCONCLUSIVE_BASES,
    (Archetype.ABSENCE, Status.INCONCLUSIVE): _INCONCLUSIVE_BASES,
    (Archetype.MEASUREMENT, Status.INCONCLUSIVE): _INCONCLUSIVE_BASES,
}
"""Permitted status and basis combinations per archetype (SPECIFICATION.md Section 6.2)."""

_REQUIRED_FINDING_SUFFIX: Final = {
    Basis.PREREQUISITE_FAILED: "prerequisite",
    Basis.NO_SUBJECT: "no-subject",
}


@dataclass(frozen=True, slots=True)
class RuleResult:
    """The evaluated outcome of one rule."""

    spec: RuleSpec
    status: Status
    basis: Basis
    points: int
    summary: str
    evidence: tuple[str, ...] = ()
    findings: tuple[Finding, ...] = ()
    inconclusive_reasons: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_instance(self.spec, RuleSpec, "spec")
        _require_instance(self.status, Status, "status")
        _require_instance(self.basis, Basis, "basis")
        if self.basis not in ALLOWED_BASES[(self.spec.archetype, self.status)]:
            raise ValueError(
                f"basis {self.basis} is not permitted for a {self.spec.archetype} rule "
                f"with status {self.status}"
            )
        if self.basis in _PREREQUISITE_BASES and self.spec.prerequisite is None:
            raise ValueError(f"{self.spec.id} has no prerequisite")
        expected_points = self.spec.weight if self.status is Status.PASS else 0
        _require_int(self.points, "points", minimum=0)
        if self.points != expected_points:
            raise ValueError(f"points must be {expected_points} for status {self.status}")
        _require_message(self.summary, "summary")
        self._validate_evidence()
        self._validate_findings()
        self._validate_inconclusive_reasons()

    def _validate_evidence(self) -> None:
        _require_instance(self.evidence, tuple, "evidence")
        for item in self.evidence:
            _require_message(item, "evidence item")

    def _validate_findings(self) -> None:
        _require_instance(self.findings, tuple, "findings")
        for finding in self.findings:
            _require_instance(finding, Finding, "finding")
            if finding.rule_id != self.spec.id:
                raise ValueError("every finding must belong to the result's rule")
        if self.status is Status.FAIL and not self.findings:
            raise ValueError("a failing result requires at least one finding")
        if self.status is not Status.FAIL and self.findings:
            raise ValueError(f"a result with status {self.status} must not have findings")
        suffix = _REQUIRED_FINDING_SUFFIX.get(self.basis)
        if suffix is not None:
            required = f"{self.spec.id}.{suffix}"
            if all(finding.code != required for finding in self.findings):
                raise ValueError(f"basis {self.basis} requires a '{required}' finding")

    def _validate_inconclusive_reasons(self) -> None:
        _require_instance(self.inconclusive_reasons, tuple, "inconclusive_reasons")
        for reason in self.inconclusive_reasons:
            if _REASON_PATTERN.fullmatch(_require_str(reason, "inconclusive reason")) is None:
                raise ValueError("inconclusive reasons must be snake_case codes")
        if self.status is Status.INCONCLUSIVE and not self.inconclusive_reasons:
            raise ValueError("an inconclusive result requires at least one reason")
        if self.status is not Status.INCONCLUSIVE and self.inconclusive_reasons:
            raise ValueError(f"a result with status {self.status} must not have reasons")
        issues = tuple(Issue(reason) for reason in self.inconclusive_reasons)
        if issues != ordered_issues(issues):
            raise ValueError("inconclusive reasons must be distinct and in catalog order")
        if self.basis is Basis.PREREQUISITE_INCONCLUSIVE:
            if issues != (Issue.PREREQUISITE_INCONCLUSIVE,):
                raise ValueError("a prerequisite basis requires the prerequisite issue")
        elif Issue.PREREQUISITE_INCONCLUSIVE in issues:
            raise ValueError("a prerequisite issue requires the prerequisite basis")

    @property
    def max_points(self) -> int:
        return self.spec.weight


# --- Scan and read models (SPECIFICATION.md Sections 5.2 to 5.10) -------------------------


class EntryKind(StrEnum):
    """Kind of a directory entry, determined without following links (Section 5.2)."""

    FILE = "file"
    DIRECTORY = "directory"
    LINK = "link"
    SPECIAL = "special"
    OFFLINE = "offline"
    REPARSE_POINT = "reparse_point"


class ExclusionGroup(StrEnum):
    """Groups of excluded directory names (Section 5.3)."""

    VERSION_CONTROL = "version_control"
    VIRTUAL_ENVIRONMENT = "virtual_environment"
    DEPENDENCIES = "dependencies"
    CACHES = "caches"
    GENERATED_ARTIFACTS = "generated_artifacts"


class DiagnosticCode(StrEnum):
    """Diagnostics that do not create a coverage gap (Section 5.10)."""

    MALFORMED_FILE = "malformed_file"
    UNSUPPORTED_ENCODING = "unsupported_encoding"


class Classification(StrEnum):
    """Content classification of a regular file (Section 5.6)."""

    TEXT = "text"
    BINARY = "binary"
    UNREAD = "unread"


class Encoding(StrEnum):
    """Detected text encoding (Section 5.6)."""

    UTF_8 = "utf-8"
    UTF_8_SIG = "utf-8-sig"
    UTF_16 = "utf-16"
    UNSUPPORTED = "unsupported"


DETAIL_PATTERN: Final = re.compile(r"[A-Z][A-Z0-9_]{0,31}")
"""Skip and diagnostic details are symbolic codes such as errno names (``EACCES``)."""

_SKIP_ORDER: Final = {reason: index for index, reason in enumerate(SkipReason)}
_DIRECTORY_LIKE: Final = frozenset(
    {EntryKind.DIRECTORY, EntryKind.OFFLINE, EntryKind.REPARSE_POINT}
)
_UNREAD_REASONS: Final = frozenset(
    {
        SkipReason.FILE_TOO_LARGE,
        SkipReason.READ_BUDGET_EXHAUSTED,
        SkipReason.CHANGED_DURING_SCAN,
        SkipReason.PERMISSION_DENIED,
        SkipReason.IO_ERROR,
        SkipReason.OFFLINE_FILE,
    }
)
GIT_NAME_KEY: Final = name_key(".git")


def _require_path(value: object, name: str, *, allow_root: bool) -> RelPath:
    if not isinstance(value, RelPath):
        raise TypeError(f"{name} must be a RelPath, not {type(value).__name__}")
    if value.is_root and not allow_root:
        raise ValueError(f"{name} must not be the root")
    return value


def _require_detail(value: object) -> None:
    if value is not None and DETAIL_PATTERN.fullmatch(_require_str(value, "detail")) is None:
        raise ValueError("detail must be a symbolic code such as an errno name")


def _require_identity(value: object, name: str) -> None:
    if (
        not isinstance(value, tuple)
        or len(value) != 2
        or any(type(part) is not int or part < 0 for part in value)
    ):
        raise ValueError(f"{name} must be a (st_dev, st_ino) tuple of two non-negative ints")


def _require_tuple_of(value: object, expected: type, name: str) -> tuple:
    if not isinstance(value, tuple):
        raise TypeError(f"{name} must be a tuple")
    for item in value:
        _require_instance(item, expected, f"item of {name}")
    return value


def _require_strictly_increasing(keys: list, name: str) -> None:
    if any(earlier >= later for earlier, later in pairwise(keys)):
        raise ValueError(f"{name} must be sorted and free of duplicates")


@dataclass(frozen=True, slots=True)
class Entry:
    """A directory entry recorded during traversal.

    ``raw_name`` is the name as returned by the operating system (it may differ from the
    NFC-normalized ``path.name``) and is used only to access the file system.
    """

    path: RelPath
    kind: EntryKind
    raw_name: str = field(repr=False)
    size: int | None = None
    identity: tuple[int, int] | None = field(default=None, repr=False)
    mtime_ns: int | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        _require_path(self.path, "path", allow_root=False)
        _require_instance(self.kind, EntryKind, "kind")
        if normalize_name(_require_str(self.raw_name, "raw_name")) != self.path.name:
            raise ValueError("raw_name must normalize to the last path component")
        if self.kind is EntryKind.FILE:
            _require_int(self.size, "size", minimum=0)
            _require_identity(self.identity, "identity")
            if type(self.mtime_ns) is not int:
                raise TypeError("mtime_ns of a file must be an int")
        elif self.kind is EntryKind.DIRECTORY:
            _require_identity(self.identity, "identity")
            if self.size is not None or self.mtime_ns is not None:
                raise ValueError("a directory entry has no size or modification time")
        elif self.size is not None or self.identity is not None or self.mtime_ns is not None:
            raise ValueError(f"a {self.kind} entry has no size, identity or modification time")

    @property
    def depth(self) -> int:
        return self.path.depth


@dataclass(frozen=True, slots=True)
class Skip:
    """An entry that was not traversed or read, with the reason (Section 5.10)."""

    path: RelPath
    reason: SkipReason
    detail: str | None = None

    def __post_init__(self) -> None:
        _require_path(self.path, "path", allow_root=True)
        _require_instance(self.reason, SkipReason, "reason")
        _require_detail(self.detail)

    @property
    def sort_key(self) -> tuple[RelPath, int]:
        return (self.path, _SKIP_ORDER[self.reason])


@dataclass(frozen=True, slots=True)
class Exclusion:
    """A directory excluded by name or marker (Section 5.3)."""

    path: RelPath
    group: ExclusionGroup

    def __post_init__(self) -> None:
        _require_path(self.path, "path", allow_root=False)
        _require_instance(self.group, ExclusionGroup, "group")


@dataclass(frozen=True, slots=True)
class Diagnostic:
    """A non-gap observation about a file, such as an unsupported encoding."""

    code: DiagnosticCode
    path: RelPath
    detail: str | None = None
    line: int | None = None

    def __post_init__(self) -> None:
        _require_instance(self.code, DiagnosticCode, "code")
        _require_path(self.path, "path", allow_root=False)
        _require_detail(self.detail)
        if self.line is not None:
            _require_int(self.line, "line", minimum=1)


@dataclass(frozen=True, slots=True)
class ScanStatistics:
    """Counters of the traversal. ``entries_examined`` counts every entry taken from a
    directory listing, including entries of listings that were discarded."""

    entries_examined: int = 0
    directories_listed: int = 0
    files_seen: int = 0
    links_skipped: int = 0
    special_files_skipped: int = 0
    directories_excluded: int = 0

    def __post_init__(self) -> None:
        for name in self.__dataclass_fields__:
            _require_int(getattr(self, name), name, minimum=0)


@dataclass(frozen=True, slots=True)
class Inventory:
    """The immutable result of a traversal (Sections 5.2, 5.3 and 5.10).

    ``entries`` are sorted by path. A directory in ``incomplete_directories`` was not fully
    listed, so evidence could exist there without being recorded.
    """

    root: ScanRoot
    vcs: str | None
    entries: tuple[Entry, ...]
    excluded: tuple[Exclusion, ...]
    skips: tuple[Skip, ...]
    incomplete_directories: tuple[RelPath, ...]
    statistics: ScanStatistics
    _index: Mapping[RelPath, Entry] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        _require_instance(self.root, ScanRoot, "root")
        _require_instance(self.statistics, ScanStatistics, "statistics")
        entries = _require_tuple_of(self.entries, Entry, "entries")
        _require_strictly_increasing([entry.path for entry in entries], "entries")
        index = {entry.path: entry for entry in entries}
        object.__setattr__(self, "_index", MappingProxyType(index))
        for entry in entries:
            self._require_listed_parent(entry.path, "entry")

        excluded = _require_tuple_of(self.excluded, Exclusion, "excluded")
        _require_strictly_increasing([item.path for item in excluded], "excluded")
        for item in excluded:
            target = index.get(item.path)
            if target is None or target.kind is not EntryKind.DIRECTORY:
                raise ValueError("an excluded path must be a recorded directory")

        skips = _require_tuple_of(self.skips, Skip, "skips")
        _require_strictly_increasing([skip.sort_key for skip in skips], "skips")
        for skip in skips:
            if not skip.path.is_root:
                self._require_listed_parent(skip.path, "skip")
        excluded_skips = {skip.path for skip in skips if skip.reason is SkipReason.EXCLUDED}
        if excluded_skips != {item.path for item in excluded}:
            raise ValueError("every exclusion needs exactly one 'excluded' skip")

        incomplete = _require_tuple_of(self.incomplete_directories, RelPath, "incomplete")
        _require_strictly_increasing(list(incomplete), "incomplete_directories")
        gap_paths = {skip.path for skip in skips if skip.reason.is_gap}
        gap_parents = {path.parent for path in gap_paths if not path.is_root}
        for directory in incomplete:
            if not directory.is_root and index.get(directory) is None:
                raise ValueError("an incomplete directory must be the root or a recorded entry")
            if not directory.is_root and index[directory].kind not in _DIRECTORY_LIKE:
                raise ValueError("an incomplete directory must be directory-like")
            if directory not in gap_paths and directory not in gap_parents:
                raise ValueError("an incomplete directory needs a gap skip at it or a child")

        if self.vcs not in (None, "git"):
            raise ValueError("vcs must be 'git' or None")
        has_git = any(
            entry.depth == 1
            and name_key(entry.path.name) == GIT_NAME_KEY
            and entry.kind in (EntryKind.FILE, EntryKind.DIRECTORY)
            for entry in entries
        )
        if (self.vcs == "git") is not has_git:
            raise ValueError("vcs must be 'git' exactly when a root .git file or directory exists")

    def _require_listed_parent(self, path: RelPath, name: str) -> None:
        parent = path.parent
        if not parent.is_root:
            owner = self._index.get(parent)
            if owner is None or owner.kind is not EntryKind.DIRECTORY:
                raise ValueError(f"the parent of a {name} must be a recorded directory")

    def entry(self, path: RelPath) -> Entry | None:
        """Return the entry recorded at ``path``, or ``None``."""
        return self._index.get(path)

    @property
    def complete(self) -> bool:
        """Whether the traversal recorded no coverage gap."""
        return not any(skip.reason.is_gap for skip in self.skips)

    @property
    def incomplete_reasons(self) -> tuple[SkipReason, ...]:
        """Distinct gap reasons in the order of Section 5.10."""
        present = {skip.reason for skip in self.skips if skip.reason.is_gap}
        return tuple(reason for reason in SkipReason if reason in present)

    def readable_files(self) -> Iterator[Entry]:
        """Regular files eligible for reading, in path order (``.git`` files are not read)."""
        for entry in self.entries:
            if entry.kind is EntryKind.FILE and name_key(entry.path.name) != GIT_NAME_KEY:
                yield entry


_CODECS: Final = {
    Encoding.UTF_8: "utf-8",
    Encoding.UTF_8_SIG: "utf-8-sig",
    Encoding.UTF_16: "utf-16",
}


class Content:
    """Bytes read from a repository file, kept for later analysis only.

    The bytes are repository content and may contain secrets, so ``repr`` and ``str`` show
    only the size, and instances refuse to be pickled or copied.
    """

    __slots__ = ("_data", "_encoding")
    _data: bytes
    _encoding: Encoding

    def __init__(self, data: bytes, encoding: Encoding) -> None:
        if type(data) is not bytes:
            raise TypeError("data must be bytes")
        _require_instance(encoding, Encoding, "encoding")
        object.__setattr__(self, "_data", data)
        object.__setattr__(self, "_encoding", encoding)

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("Content is immutable")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("Content is immutable")

    def __reduce_ex__(self, protocol: object) -> object:
        raise TypeError("Content cannot be serialized or copied")

    def __repr__(self) -> str:
        return f"<Content: {len(self._data)} bytes, {self._encoding}>"

    __str__ = __repr__

    @property
    def size(self) -> int:
        return len(self._data)

    @property
    def encoding(self) -> Encoding:
        return self._encoding

    def raw(self) -> bytes:
        """Return the bytes exactly as read."""
        return self._data

    def text(self) -> str:
        """Return the decoded text. Decoding was verified when the file was read."""
        codec = _CODECS.get(self._encoding)
        if codec is None:
            raise ValueError("the content is not in a supported text encoding")
        return self._data.decode(codec)


@dataclass(frozen=True, slots=True)
class FileRead:
    """The outcome of reading one regular file (Sections 5.4 to 5.6).

    ``bytes_read`` counts every byte taken from the file, including bytes of a read whose
    result was rejected.
    """

    path: RelPath
    classification: Classification
    bytes_read: int
    encoding: Encoding | None = None
    line_count: int | None = None
    skip_reason: SkipReason | None = None
    skip_detail: str | None = None
    content: Content | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        _require_path(self.path, "path", allow_root=False)
        _require_instance(self.classification, Classification, "classification")
        _require_int(self.bytes_read, "bytes_read", minimum=0)
        if self.skip_reason is not None:
            _require_instance(self.skip_reason, SkipReason, "skip_reason")
        elif self.skip_detail is not None:
            raise ValueError("a detail requires a skip reason")
        _require_detail(self.skip_detail)
        if self.classification is Classification.TEXT:
            self._validate_text()
        else:
            if (self.encoding, self.line_count, self.content) != (None, None, None):
                raise ValueError(f"a {self.classification} result has no text attributes")
            allowed = (
                {None, SkipReason.OVERSIZED_BINARY}
                if self.classification is Classification.BINARY
                else _UNREAD_REASONS
            )
            if self.skip_reason not in allowed:
                raise ValueError(f"skip reason not permitted for a {self.classification} result")
        if self.skip_reason is SkipReason.READ_BUDGET_EXHAUSTED and self.bytes_read:
            raise ValueError("a file refused by the read budget has no bytes read")

    def _validate_text(self) -> None:
        _require_instance(self.encoding, Encoding, "encoding")
        _require_int(self.line_count, "line_count", minimum=0)
        content = self.content
        if not isinstance(content, Content):
            raise TypeError("a text result requires content")
        if self.skip_reason is not None:
            raise ValueError("a text result has no skip reason")
        if content.encoding is not self.encoding or content.size != self.bytes_read:
            raise ValueError("content must match the encoding and the number of bytes read")

    @property
    def fully_read(self) -> bool:
        """Whether the whole file was read and classified."""
        return self.classification is not Classification.UNREAD and self.skip_reason is None

    @property
    def skip(self) -> Skip | None:
        if self.skip_reason is None:
            return None
        return Skip(self.path, self.skip_reason, self.skip_detail)

    @property
    def diagnostic(self) -> Diagnostic | None:
        if self.encoding is Encoding.UNSUPPORTED:
            return Diagnostic(DiagnosticCode.UNSUPPORTED_ENCODING, self.path)
        return None


@dataclass(frozen=True, slots=True)
class ReadStatistics:
    """Counters of the reader (Section 9.2 ``files_read``, ``bytes_read``, ``binary_files``)."""

    files_read: int = 0
    bytes_read: int = 0
    binary_files: int = 0

    def __post_init__(self) -> None:
        for name in self.__dataclass_fields__:
            _require_int(getattr(self, name), name, minimum=0)


# --- Analysis models (SPECIFICATION.md Sections 4.3, 6.7 and 10) ---------------------------


class Issue(StrEnum):
    """Why evidence was not available to a rule (SPECIFICATION.md Section 6.7).

    Members are declared in the order used for ``RuleResult.inconclusive_reasons``.
    """

    OFFLINE_FILE = "offline_file"
    UNSUPPORTED_REPARSE_POINT = "unsupported_reparse_point"
    DEPTH_LIMIT = "depth_limit"
    ENTRY_LIMIT = "entry_limit"
    DIRECTORY_ENTRY_LIMIT = "directory_entry_limit"
    PERMISSION_DENIED = "permission_denied"
    IO_ERROR = "io_error"
    FILE_TOO_LARGE = "file_too_large"
    READ_BUDGET_EXHAUSTED = "read_budget_exhausted"
    CHANGED_DURING_SCAN = "changed_during_scan"
    NAME_COLLISION = "name_collision"
    LINK_NOT_FOLLOWED = "link_not_followed"
    BINARY_CONTENT = "binary_content"
    UNSUPPORTED_ENCODING = "unsupported_encoding"
    MALFORMED_FILE = "malformed_file"
    PREREQUISITE_INCONCLUSIVE = "prerequisite_inconclusive"

    @classmethod
    def from_skip(cls, reason: SkipReason) -> "Issue":
        """The issue code of a gap or link skip reason."""
        if not reason.is_gap and reason is not SkipReason.LINK_NOT_FOLLOWED:
            raise ValueError(f"{reason} is a policy skip, not an evidence issue")
        return cls(reason.value)


_ISSUE_ORDER: Final = {issue: index for index, issue in enumerate(Issue)}


def ordered_issues(issues: Iterable["Issue"]) -> tuple["Issue", ...]:
    """Return the distinct ``issues`` in the fixed order of Section 6.7."""
    distinct = set(issues)
    for issue in distinct:
        _require_instance(issue, Issue, "issue")
    return tuple(sorted(distinct, key=_ISSUE_ORDER.__getitem__))


SECRET_PATTERN_IDS: Final = (
    "aws-access-key-id",
    "github-token",
    "github-fine-grained-token",
    "gitlab-token",
    "slack-token",
    "slack-webhook",
    "stripe-live-key",
    "google-api-key",
    "npm-token",
    "pypi-token",
    "anthropic-api-key",
    "openai-api-key",
    "private-key-block",
)
"""Identifiers of the secret patterns of SPECIFICATION.md Section 10, in table order."""


@dataclass(frozen=True, slots=True)
class SecretHit:
    """One potential secret: the pattern and the 1-based line only, never the value."""

    pattern_id: str
    line: int

    def __post_init__(self) -> None:
        if _require_str(self.pattern_id, "pattern_id") not in SECRET_PATTERN_IDS:
            raise ValueError("pattern_id must name a pattern of Section 10")
        _require_int(self.line, "line", minimum=1)


@dataclass(frozen=True, slots=True)
class FileAnalysis:
    """The analyzed outcome of one regular file (Sections 5.5, 5.6 and 10).

    Raw content is retained only for files whose content a rule needs (``content``);
    it is excluded from ``repr`` and equality. ``secret_hit_total`` counts every match,
    including matches beyond the per-file location cap.
    """

    path: RelPath
    classification: Classification
    bytes_read: int
    encoding: Encoding | None = None
    line_count: int | None = None
    skip_reason: SkipReason | None = None
    skip_detail: str | None = None
    secret_hits: tuple[SecretHit, ...] = ()
    secret_hit_total: int = 0
    content: Content | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        _require_path(self.path, "path", allow_root=False)
        _require_instance(self.classification, Classification, "classification")
        _require_int(self.bytes_read, "bytes_read", minimum=0)
        if self.skip_reason is not None:
            _require_instance(self.skip_reason, SkipReason, "skip_reason")
        elif self.skip_detail is not None:
            raise ValueError("a detail requires a skip reason")
        _require_detail(self.skip_detail)
        hits = _require_tuple_of(self.secret_hits, SecretHit, "secret_hits")
        _require_int(self.secret_hit_total, "secret_hit_total", minimum=len(hits))
        order = [(hit.line, SECRET_PATTERN_IDS.index(hit.pattern_id)) for hit in hits]
        if order != sorted(order):
            raise ValueError("secret_hits must be ordered by line, then by pattern")
        if self.classification is Classification.TEXT:
            _require_instance(self.encoding, Encoding, "encoding")
            _require_int(self.line_count, "line_count", minimum=0)
            if self.skip_reason is not None:
                raise ValueError("a text result has no skip reason")
            if self.content is not None:
                _require_instance(self.content, Content, "content")
                if self.content.encoding is not self.encoding:
                    raise ValueError("retained content must match the encoding")
                if self.content.size != self.bytes_read:
                    raise ValueError("retained content must match the number of bytes read")
        else:
            if (self.encoding, self.line_count, self.content) != (None, None, None):
                raise ValueError(f"a {self.classification} result has no text attributes")
            if hits or self.secret_hit_total:
                raise ValueError("only text files are scanned for secrets")
            allowed = (
                {None, SkipReason.OVERSIZED_BINARY}
                if self.classification is Classification.BINARY
                else _UNREAD_REASONS
            )
            if self.skip_reason not in allowed:
                raise ValueError(f"skip reason not permitted for a {self.classification} result")
            if self.skip_reason is SkipReason.READ_BUDGET_EXHAUSTED and self.bytes_read:
                raise ValueError("a read budget refusal cannot have read any bytes")

    @property
    def fully_read(self) -> bool:
        return self.classification is not Classification.UNREAD and self.skip_reason is None

    @property
    def skip(self) -> Skip | None:
        if self.skip_reason is None:
            return None
        return Skip(self.path, self.skip_reason, self.skip_detail)

    @property
    def diagnostic(self) -> Diagnostic | None:
        if self.encoding is Encoding.UNSUPPORTED:
            return Diagnostic(DiagnosticCode.UNSUPPORTED_ENCODING, self.path)
        return None

    @property
    def text_issue(self) -> Issue | None:
        """Why decoded text is unavailable, or ``None`` if it is available (Section 6.7)."""
        if self.classification is Classification.UNREAD:
            return Issue.from_skip(self.skip_reason)  # type: ignore[arg-type]
        if self.classification is Classification.BINARY:
            return Issue.BINARY_CONTENT
        if self.encoding is Encoding.UNSUPPORTED:
            return Issue.UNSUPPORTED_ENCODING
        return None
