"""Repository structure rules STR-001 to STR-006 (SPECIFICATION.md Section 7.4)."""

from collections import defaultdict
from typing import Final

from repoaudit.context import ROOT, AuditContext
from repoaudit.facts import names
from repoaudit.facts.ci import text_lines
from repoaudit.models import Basis, EntryKind, Issue, RuleResult, RuleSpec, SkipReason
from repoaudit.paths import RelPath, name_key
from repoaudit.rules.base import (
    Evaluator,
    Problem,
    display_list,
    failed,
    inconclusive,
    no_subject,
    passed,
    presence,
)

ROOT_FILE_LIMIT: Final = 30
_RESERVED_CHARACTERS: Final = frozenset('<>:"|?*')
_RESERVED_STEMS: Final = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"{prefix}{suffix}" for prefix in ("com", "lpt") for suffix in "0123456789¹²³"}
)


def has_pattern_line(text: str) -> bool:
    """A line that, trimmed, is non-empty and does not start with ``#`` (STR-001/003)."""
    return any((line := raw.strip()) and not line.startswith("#") for raw in text_lines(text))


def _definition_file(key: str, code: str, what: str) -> Evaluator:
    def evaluate(spec: RuleSpec, context: AuditContext) -> RuleResult:
        candidates = context.root_candidates(lambda name: name_key(name) == key)
        issues = list(candidates.issues)
        empty: list[Problem] = []
        for entry in candidates.files:
            text, issue = context.text(entry.path)
            if text is None:
                issues.append(issue)  # type: ignore[arg-type]
            elif has_pattern_line(text):
                return passed(
                    spec, f"The {key} file defines {what}.", display_list([entry.path], context)
                )
            else:
                empty.append(Problem(code, f"The file defines no {what}.", entry.path))
        if issues:
            return inconclusive(spec, issues)
        if empty:
            return failed(
                spec, Basis.EVIDENCE_ABSENT, f"The {key} file defines no {what}.", empty, context
            )
        return failed(
            spec,
            Basis.EVIDENCE_ABSENT,
            f"No {key} file was found at the repository root.",
            [Problem("missing", f"No {key} file at the repository root.")],
            context,
        )

    return evaluate


str_001 = _definition_file(names.GITIGNORE, "no-patterns", "patterns")
str_003 = _definition_file(names.GITATTRIBUTES, "no-rules", "rules")


def str_002(spec: RuleSpec, context: AuditContext) -> RuleResult:
    return presence(
        spec,
        context.existing([ROOT], names.is_manifest),
        context,
        found="A project manifest is present at the repository root.",
        absent="No project manifest was found at the repository root.",
        message="No project manifest at the repository root.",
    )


def str_004(spec: RuleSpec, context: AuditContext) -> RuleResult:
    limit = context.limits.large_file_bytes
    files = context.coverage.regular_files()
    large = [
        Problem("large-file", f"File size is {entry.size} bytes.", entry.path)
        for entry in files
        if entry.size is not None and entry.size > limit
    ]
    if large:
        return failed(
            spec,
            Basis.VIOLATION_FOUND,
            f"{len(large)} file(s) exceed {limit} bytes.",
            large,
            context,
        )
    issues = (*context.coverage.tree_issues(), *context.coverage.content_gap_issues(lambda _: True))
    if issues:
        return inconclusive(spec, issues)
    if not files:
        return no_subject(spec, "The repository contains no files.", "No files to check.", context)
    return passed(spec, f"No file exceeds {limit} bytes.")


def _name_problem(path: RelPath) -> Problem | None:
    name = path.name
    if any(character in _RESERVED_CHARACTERS or ord(character) < 0x20 for character in name):
        return Problem("reserved-character", "Name contains a reserved character.", path)
    if name_key(name.split(".", 1)[0]) in _RESERVED_STEMS:
        return Problem("reserved-name", "Name is reserved on Windows.", path)
    if name.endswith((" ", ".")):
        return Problem("trailing-character", "Name ends with a space or a period.", path)
    return None


def str_005(spec: RuleSpec, context: AuditContext) -> RuleResult:
    coverage = context.coverage
    excluded = {item.path for item in context.inventory.excluded}
    entries = [entry.path for entry in context.inventory.entries if entry.path not in excluded]
    siblings: dict[tuple[RelPath, str], list[RelPath]] = defaultdict(list)
    for path in entries:
        siblings[(path.parent, name_key(path.name))].append(path)
    case_collisions = {path for group in siblings.values() for path in group[1:]}
    problems: list[Problem] = []
    for path in sorted({*entries, *coverage.unknown} - excluded):
        problem = _name_problem(path)
        if problem is not None:
            problems.append(problem)
        elif path in case_collisions:
            problems.append(Problem("case-collision", "Name collides with a sibling name.", path))
    # An NFC collision is a separate discarded entry sharing the same display path.
    collisions = sorted(
        skip.path for skip in context.inventory.skips if skip.reason is SkipReason.NAME_COLLISION
    )
    problems.extend(
        Problem("case-collision", "Name collides with a sibling name.", path) for path in collisions
    )
    if problems:
        return failed(
            spec,
            Basis.VIOLATION_FOUND,
            f"{len(problems)} non-portable file name(s) found.",
            problems,
            context,
        )
    issues = coverage.tree_issues()
    if issues:
        return inconclusive(spec, issues)
    if not entries:
        return no_subject(
            spec, "The repository contains no entries.", "No names to check.", context
        )
    return passed(spec, "All file names are portable.")


def str_006(spec: RuleSpec, context: AuditContext) -> RuleResult:
    coverage = context.coverage
    issues: list[Issue] = list(coverage.unlisted.get(RelPath(), ()))
    for path, path_issues in coverage.unknown.items():
        if path.depth == 1 and not path.name.startswith("."):
            issues.extend(path_issues)
    for entry in coverage.content_gaps:
        if entry.path.depth == 1 and not entry.path.name.startswith("."):
            issues.append(
                Issue.OFFLINE_FILE
                if entry.kind is EntryKind.OFFLINE
                else Issue.UNSUPPORTED_REPARSE_POINT
            )
    if issues:
        return inconclusive(spec, issues)
    count = sum(
        1
        for entry in coverage.children(RelPath())
        if entry.kind is EntryKind.FILE and not entry.path.name.startswith(".")
    )
    if count == 0:
        return no_subject(
            spec,
            "The repository root contains no non-hidden files.",
            "No non-hidden files in the repository root.",
            context,
        )
    if count > ROOT_FILE_LIMIT:
        return failed(
            spec,
            Basis.THRESHOLD_NOT_MET,
            f"The repository root contains {count} non-hidden files; at most "
            f"{ROOT_FILE_LIMIT} are expected.",
            [Problem("cluttered", f"{count} non-hidden files in the repository root.")],
            context,
        )
    return passed(spec, f"The repository root contains {count} non-hidden file(s).")


EVALUATORS: dict[str, Evaluator] = {
    "STR-001": str_001,
    "STR-002": str_002,
    "STR-003": str_003,
    "STR-004": str_004,
    "STR-005": str_005,
    "STR-006": str_006,
}
