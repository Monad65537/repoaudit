"""Single-pass content analysis (SPECIFICATION.md Sections 5.5, 5.6 and 10).

Every non-excluded regular file of the inventory (except ``.git`` pointer files) is
read exactly once through :class:`repoaudit.reader.FileReader`, in the deterministic
priority order of Section 5.5, under one shared read budget. Each text file is scanned for
potential secrets while its bytes are available. Afterwards the bytes are dropped unless a
rule needs the file's content (``facts.names.needs_content``); only hits (pattern and line)
and counts are kept for all other files.
"""

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from repoaudit import secrets
from repoaudit.facts.names import is_priority, needs_content
from repoaudit.limits import DEFAULT_LIMITS, ScanLimits
from repoaudit.models import (
    Classification,
    Diagnostic,
    Entry,
    FileAnalysis,
    FileRead,
    Inventory,
    ReadStatistics,
    SecretHit,
    Skip,
)
from repoaudit.paths import RelPath
from repoaudit.reader import FileReader

ReaderFactory = Callable[[Inventory, ScanLimits], FileReader]


def read_order(inventory: Inventory) -> tuple[Entry, ...]:
    """Priority files in sort-key order, then all other files in sort-key order."""
    files = tuple(inventory.readable_files())
    return tuple(entry for entry in files if is_priority(entry.path)) + tuple(
        entry for entry in files if not is_priority(entry.path)
    )


@dataclass(frozen=True, slots=True)
class Analysis:
    """Immutable result of analyzing every readable file of an inventory."""

    files: tuple[FileAnalysis, ...]
    """One result per readable file, in sort-key order."""
    order: tuple[RelPath, ...]
    """The order in which files were read."""
    statistics: ReadStatistics
    _index: Mapping[RelPath, FileAnalysis] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        paths = [item.path for item in self.files]
        if paths != sorted(paths) or len(set(paths)) != len(paths):
            raise ValueError("files must be unique and in sort-key order")
        if sorted(self.order) != paths:
            raise ValueError("order must list every analyzed file exactly once")
        object.__setattr__(
            self, "_index", MappingProxyType({item.path: item for item in self.files})
        )

    def file(self, path: RelPath) -> FileAnalysis | None:
        return self._index.get(path)

    @property
    def read_skips(self) -> tuple[Skip, ...]:
        """Read skips in path order, including oversized binary files."""
        return tuple(skip for item in self.files if (skip := item.skip) is not None)

    @property
    def diagnostics(self) -> tuple[Diagnostic, ...]:
        return tuple(d for item in self.files if (d := item.diagnostic) is not None)

    def text_files(self) -> Iterator[FileAnalysis]:
        """Files classified as text (the subject set of SEC-002)."""
        return (item for item in self.files if item.classification is Classification.TEXT)


def _analyze_one(read: FileRead, limits: ScanLimits) -> FileAnalysis:
    hits: tuple[SecretHit, ...] = ()
    total = 0
    content = read.content
    if read.classification is Classification.TEXT and content is not None:
        found = secrets.scan(
            content.raw(), content.encoding, max_hits=limits.max_secret_hits_per_file
        )
        hits, total = found.hits, found.total
    return FileAnalysis(
        path=read.path,
        classification=read.classification,
        bytes_read=read.bytes_read,
        encoding=read.encoding,
        line_count=read.line_count,
        skip_reason=read.skip_reason,
        skip_detail=read.skip_detail,
        secret_hits=hits,
        secret_hit_total=total,
        content=content if needs_content(read.path) else None,
    )


def analyze(
    inventory: Inventory,
    limits: ScanLimits = DEFAULT_LIMITS,
    *,
    reader_factory: ReaderFactory = FileReader,
) -> Analysis:
    """Read and analyze every readable file of ``inventory`` once."""
    if not isinstance(inventory, Inventory):
        raise TypeError("inventory must be an Inventory")
    if not isinstance(limits, ScanLimits):
        raise TypeError("limits must be a ScanLimits instance")
    reader = reader_factory(inventory, limits)
    if not isinstance(reader, FileReader):
        raise TypeError("reader_factory must return a FileReader")
    order = read_order(inventory)
    results = [_analyze_one(reader.read(entry.path), limits) for entry in order]
    return Analysis(
        files=tuple(sorted(results, key=lambda item: item.path)),
        order=tuple(entry.path for entry in order),
        statistics=reader.statistics,
    )
