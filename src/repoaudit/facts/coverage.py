"""Which parts of the tree were inspected (SPECIFICATION.md Section 6.7).

The inventory records three kinds of traversal gap, and this module keeps them apart:

- *unlisted directories*: the root or a directory-like entry whose listing is missing;
- *unknown entries*: listed names whose kind is unknown (``lstat`` failure, name
  collision); such an entry could be a directory and hide anything;
- *content gaps*: offline and non-link reparse entries that are not directories; their
  names are known, their size and content are not.
"""

from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType

from repoaudit.models import Entry, EntryKind, Inventory, Issue, SkipReason, ordered_issues
from repoaudit.paths import RelPath, name_key

NamePredicate = Callable[[str], bool]

_BLOCKED_KINDS = {
    EntryKind.LINK: Issue.LINK_NOT_FOLLOWED,
    EntryKind.OFFLINE: Issue.OFFLINE_FILE,
    EntryKind.REPARSE_POINT: Issue.UNSUPPORTED_REPARSE_POINT,
}


class LocationState(StrEnum):
    LISTED = "listed"
    ABSENT = "absent"
    EXCLUDED = "excluded"
    NOT_INSPECTABLE = "not_inspectable"


@dataclass(frozen=True, slots=True)
class Location:
    """The state of a named location and, if listed, the directories it resolves to.

    On case-sensitive file systems one location name can match several directories
    (for example ``docs`` and ``Docs``); all of them are searched.
    """

    state: LocationState
    directories: tuple[RelPath, ...] = ()
    issues: tuple[Issue, ...] = ()


@dataclass(frozen=True, slots=True)
class Candidates:
    """Regular files matching a predicate, and issues for matching names that could not be
    inspected (links, offline or reparse entries, unknown entries, uninspected locations)."""

    files: tuple[Entry, ...] = ()
    issues: tuple[Issue, ...] = ()

    def __add__(self, other: "Candidates") -> "Candidates":
        files = tuple(sorted({*self.files, *other.files}, key=lambda entry: entry.path))
        return Candidates(files, ordered_issues((*self.issues, *other.issues)))


@dataclass(frozen=True, slots=True)
class Coverage:
    """Derived, immutable view of the inventory's traversal coverage."""

    inventory: Inventory
    unlisted: MappingProxyType = field(repr=False)  # RelPath -> tuple[Issue, ...]
    unknown: MappingProxyType = field(repr=False)  # RelPath -> tuple[Issue, ...]
    content_gaps: tuple[Entry, ...] = field(repr=False)
    _children: MappingProxyType = field(repr=False)  # RelPath -> tuple[Entry, ...]
    _unknown_children: MappingProxyType = field(repr=False)  # RelPath -> tuple[RelPath, ...]
    _excluded: frozenset[RelPath] = field(repr=False)

    @classmethod
    def of(cls, inventory: Inventory) -> "Coverage":
        incomplete = set(inventory.incomplete_directories)
        unlisted: dict[RelPath, set[Issue]] = defaultdict(set)
        unknown: dict[RelPath, set[Issue]] = defaultdict(set)
        for skip in inventory.skips:
            if not skip.reason.is_gap:
                continue
            issue = Issue.from_skip(skip.reason)
            entry = inventory.entry(skip.path)
            if skip.path.is_root:
                unlisted[skip.path].add(issue)
            elif skip.reason is SkipReason.NAME_COLLISION or entry is None:
                unknown[skip.path].add(issue)
            elif entry.kind is EntryKind.DIRECTORY or skip.path in incomplete:
                unlisted[skip.path].add(issue)
        children: dict[RelPath, list[Entry]] = defaultdict(list)
        for entry in inventory.entries:
            children[entry.path.parent].append(entry)
        unknown_children: dict[RelPath, list[RelPath]] = defaultdict(list)
        for path in sorted(unknown):
            unknown_children[path.parent].append(path)
        content_gaps = tuple(
            entry
            for entry in inventory.entries
            if entry.kind in (EntryKind.OFFLINE, EntryKind.REPARSE_POINT)
            and entry.path not in unlisted
        )
        return cls(
            inventory=inventory,
            unlisted=MappingProxyType({p: ordered_issues(i) for p, i in sorted(unlisted.items())}),
            unknown=MappingProxyType({p: ordered_issues(i) for p, i in sorted(unknown.items())}),
            content_gaps=content_gaps,
            _children=MappingProxyType({p: tuple(c) for p, c in children.items()}),
            _unknown_children=MappingProxyType({p: tuple(c) for p, c in unknown_children.items()}),
            _excluded=frozenset(exclusion.path for exclusion in inventory.excluded),
        )

    # -- whole tree ------------------------------------------------------------------------

    @property
    def tree_listing_complete(self) -> bool:
        """No unlisted directory and no entry of unknown kind ("traversal complete")."""
        return not self.unlisted and not self.unknown

    def tree_issues(self) -> tuple[Issue, ...]:
        """Issues that make every whole-tree rule unable to confirm absence."""
        return ordered_issues(
            issue
            for issues in (*self.unlisted.values(), *self.unknown.values())
            for issue in issues
        )

    def content_gap_issues(self, predicate: Callable[[RelPath], bool]) -> tuple[Issue, ...]:
        """Issues of non-directory offline or reparse entries whose path matches."""
        return ordered_issues(
            _BLOCKED_KINDS[entry.kind] for entry in self.content_gaps if predicate(entry.path)
        )

    # -- locations -------------------------------------------------------------------------

    def children(self, directory: RelPath) -> tuple[Entry, ...]:
        return self._children.get(directory, ())

    def location(self, names: Iterable[str]) -> Location:
        """Resolve a location below the root, matching each name case-insensitively."""
        directories = [RelPath()]
        if RelPath() in self.unlisted:
            return Location(LocationState.NOT_INSPECTABLE, issues=self.unlisted[RelPath()])
        issues: list[Issue] = []
        for name in names:
            key = name_key(name)
            excluded = False
            found: list[RelPath] = []
            for directory in directories:
                for entry in self.children(directory):
                    if name_key(entry.path.name) != key:
                        continue
                    if entry.kind in _BLOCKED_KINDS:
                        issues.append(_BLOCKED_KINDS[entry.kind])
                    elif entry.kind is EntryKind.DIRECTORY:
                        if entry.path in self._excluded:
                            excluded = True
                        elif entry.path in self.unlisted:
                            issues.extend(self.unlisted[entry.path])
                        else:
                            found.append(entry.path)
                for path in self._unknown_children.get(directory, ()):
                    if name_key(path.name) == key:
                        issues.extend(self.unknown[path])
            if not found:
                if issues:
                    return Location(LocationState.NOT_INSPECTABLE, issues=ordered_issues(issues))
                return Location(LocationState.EXCLUDED if excluded else LocationState.ABSENT)
            directories = found
        return Location(LocationState.LISTED, tuple(sorted(directories)), ordered_issues(issues))

    def candidates(self, names: Iterable[str], predicate: NamePredicate) -> Candidates:
        """Regular files directly in a location whose name matches ``predicate``."""
        location = self.location(tuple(names))
        if location.state is not LocationState.LISTED:
            return Candidates(issues=location.issues)
        files: list[Entry] = []
        issues = list(location.issues)
        for directory in location.directories:
            for entry in self.children(directory):
                if not predicate(entry.path.name):
                    continue
                if entry.kind is EntryKind.FILE:
                    files.append(entry)
                elif entry.kind in _BLOCKED_KINDS:
                    issues.append(_BLOCKED_KINDS[entry.kind])
            for path in self._unknown_children.get(directory, ()):
                if predicate(path.name):
                    issues.extend(self.unknown[path])
        return Candidates(tuple(sorted(files, key=lambda e: e.path)), ordered_issues(issues))

    def regular_files(self) -> tuple[Entry, ...]:
        """All non-excluded regular files (inventory order)."""
        return tuple(entry for entry in self.inventory.entries if entry.kind is EntryKind.FILE)
