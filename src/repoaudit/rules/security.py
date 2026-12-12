"""Security hygiene rules SEC-001 to SEC-005 (SPECIFICATION.md Sections 7.4 and 10).

SEC-002 findings carry the pattern identifier, the path and the line number only. Wording
is "potential secret": a match is not verified, and nothing is sent anywhere to check it.
"""

from typing import Final

from repoaudit.context import ROOT, AuditContext
from repoaudit.facts import names
from repoaudit.facts.ci import text_lines
from repoaudit.models import Basis, EntryKind, Issue, RuleResult, RuleSpec
from repoaudit.paths import name_key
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
from repoaudit.secrets import PATTERNS_BY_ID

DOCS = ("docs",)
GITHUB = (".github",)
ENV_IGNORE_LINES: Final = frozenset(
    (".env", "/.env", ".env*", "/.env*", ".env.*", "/.env.*", "*.env", "*.env*", "**/.env",
     "**/.env*")
)  # fmt: skip


def sec_001(spec: RuleSpec, context: AuditContext) -> RuleResult:
    return presence(
        spec,
        context.existing([ROOT, DOCS, GITHUB], names.is_security_policy, non_empty=True),
        context,
        found="A security policy is present.",
        absent="No non-empty security policy was found in the root, docs/ or .github/.",
        message="No non-empty security policy in the root, docs/ or .github/.",
    )


def sec_002(spec: RuleSpec, context: AuditContext) -> RuleResult:
    problems: list[Problem] = []
    total = 0
    subjects = 0
    limit = context.limits.max_findings_per_rule
    for item in context.analysis.text_files():
        subjects += 1
        total += item.secret_hit_total
        remaining = limit - len(problems)
        if not remaining:
            continue
        hits = sorted(item.secret_hits, key=lambda hit: (hit.line, hit.pattern_id))
        problems.extend(
            Problem(
                hit.pattern_id,
                f"Potential secret ({PATTERNS_BY_ID[hit.pattern_id].description}).",
                item.path,
                hit.line,
            )
            for hit in hits[:remaining]
        )
    if total:
        return failed(
            spec,
            Basis.VIOLATION_FOUND,
            f"{total} potential secret(s) found.",
            problems,
            context,
            unlocated=total - len(problems),
        )
    if not context.scan_complete:
        return inconclusive(
            spec,
            (Issue.from_skip(reason) for reason in context.incomplete_reasons),
            "No potential secret was found in the inspected files, but the scan was incomplete.",
        )
    if not subjects:
        return no_subject(
            spec, "The repository contains no text files.", "No text files to scan.", context
        )
    return passed(spec, f"No potential secret was found in {subjects} text file(s).")


def sec_003(spec: RuleSpec, context: AuditContext) -> RuleResult:
    coverage = context.coverage
    subjects = [
        entry
        for entry in context.inventory.entries
        if entry.kind in (EntryKind.FILE, EntryKind.LINK)
    ]
    problems = [
        Problem("sensitive-file", "File name indicates sensitive content.", entry.path)
        for entry in subjects
        if names.is_sensitive(entry.path.name)
    ]
    if problems:
        return failed(
            spec,
            Basis.VIOLATION_FOUND,
            f"{len(problems)} sensitive file(s) found.",
            problems,
            context,
        )
    issues = (
        *coverage.tree_issues(),
        *coverage.content_gap_issues(lambda path: names.is_sensitive(path.name)),
    )
    if issues:
        return inconclusive(spec, issues)
    if not subjects:
        return no_subject(spec, "The repository contains no files.", "No files to check.", context)
    return passed(spec, "No sensitive files were found.")


def sec_004(spec: RuleSpec, context: AuditContext) -> RuleResult:
    candidates = context.root_candidates(lambda name: name_key(name) == names.GITIGNORE)
    issues = list(candidates.issues)
    for entry in candidates.files:
        text, issue = context.text(entry.path)
        if text is None:
            issues.append(issue)  # type: ignore[arg-type]
        elif any(line.strip() in ENV_IGNORE_LINES for line in text_lines(text)):
            return passed(
                spec, "The .gitignore file excludes environment files.",
                display_list([entry.path], context),
            )  # fmt: skip
    if issues:
        return inconclusive(spec, issues)
    return failed(
        spec,
        Basis.EVIDENCE_ABSENT,
        "The .gitignore file does not exclude environment files.",
        [Problem("missing", "No .env pattern in .gitignore.", entry.path)
         for entry in candidates.files],
        context,
    )  # fmt: skip


def sec_005(spec: RuleSpec, context: AuditContext) -> RuleResult:
    evidence = None
    for location, patterns in names.DEPENDENCY_UPDATE_LOCATIONS:
        part = context.existing(
            [location], lambda name, p=patterns: names.matches_patterns(name, p), non_empty=True
        )
        evidence = part if evidence is None else evidence + part
    return presence(
        spec,
        evidence,  # type: ignore[arg-type]
        context,
        found="Dependency update automation is configured.",
        absent="No dependency update automation configuration was found.",
        message="No Dependabot or Renovate configuration.",
    )


EVALUATORS: dict[str, Evaluator] = {
    "SEC-001": sec_001,
    "SEC-002": sec_002,
    "SEC-003": sec_003,
    "SEC-004": sec_004,
    "SEC-005": sec_005,
}
