"""Documentation rules DOC-001 to DOC-007 (SPECIFICATION.md Section 7.4)."""

import re

from repoaudit.context import ROOT, AuditContext
from repoaudit.facts import names
from repoaudit.facts.documents import (
    INSTALLATION_HEADING,
    USAGE_HEADING,
    has_heading,
    non_whitespace_count,
)
from repoaudit.models import Basis, RuleResult, RuleSpec
from repoaudit.paths import RelPath
from repoaudit.rules.base import (
    Evaluator,
    Problem,
    display_list,
    failed,
    inconclusive,
    passed,
    presence,
)

README_MINIMUM = 300
LICENSE_MINIMUM = 100
DOCS = ("docs",)
GITHUB = (".github",)


def primary_readme(context: AuditContext) -> RelPath | None:
    """The README used by DOC-002 to DOC-004: best extension, then sort key."""
    files = context.root_candidates(names.is_readme).files
    if not files:
        return None
    return min(files, key=lambda entry: (names.readme_rank(entry.path.name), entry.path)).path


def doc_001(spec: RuleSpec, context: AuditContext) -> RuleResult:
    return presence(
        spec,
        context.existing([ROOT], names.is_readme),
        context,
        found="A README file is present at the repository root.",
        absent="No README file was found at the repository root.",
        message="No README file at the repository root.",
    )


def _readme_text(spec: RuleSpec, context: AuditContext) -> tuple[RelPath, str | RuleResult]:
    path = primary_readme(context)
    if path is None:  # guaranteed by the DOC-001 prerequisite
        raise RuntimeError(f"{spec.id} evaluated without a README")
    text, issue = context.text(path)
    if text is None:
        return path, inconclusive(spec, [issue])  # type: ignore[list-item]
    return path, text


def doc_002(spec: RuleSpec, context: AuditContext) -> RuleResult:
    path, text = _readme_text(spec, context)
    if isinstance(text, RuleResult):
        return text
    count = non_whitespace_count(text)
    if count >= README_MINIMUM:
        return passed(
            spec,
            f"The README contains {count} non-whitespace characters.",
            display_list([path], context),
        )
    return failed(
        spec,
        Basis.EVIDENCE_ABSENT,
        f"The README contains {count} non-whitespace characters; at least "
        f"{README_MINIMUM} are required.",
        [Problem("too-short", f"README has {count} non-whitespace characters.", path)],
        context,
    )


def _heading_rule(pattern: re.Pattern[str], topic: str) -> Evaluator:
    def evaluate(spec: RuleSpec, context: AuditContext) -> RuleResult:
        path, text = _readme_text(spec, context)
        if isinstance(text, RuleResult):
            return text
        if has_heading(text, pattern):
            return passed(
                spec,
                f"The README has a heading about {topic}.",
                display_list([path], context),
            )
        return failed(
            spec,
            Basis.EVIDENCE_ABSENT,
            f"No README heading about {topic} was found.",
            [Problem("missing", f"README has no heading about {topic}.", path)],
            context,
        )

    return evaluate


doc_003 = _heading_rule(INSTALLATION_HEADING, "installation")
doc_004 = _heading_rule(USAGE_HEADING, "usage")


def doc_005(spec: RuleSpec, context: AuditContext) -> RuleResult:
    candidates = context.root_candidates(names.is_license)
    issues = list(candidates.issues)
    short: list[Problem] = []
    for entry in candidates.files:
        text, issue = context.text(entry.path)
        if text is None:
            issues.append(issue)  # type: ignore[arg-type]
            continue
        count = non_whitespace_count(text)
        if count >= LICENSE_MINIMUM:
            return passed(
                spec,
                "A license file with content is present.",
                display_list([entry.path], context),
            )
        short.append(
            Problem("too-short", f"License file has {count} non-whitespace characters.", entry.path)
        )
    if issues:
        return inconclusive(spec, issues)
    if short:
        return failed(
            spec,
            Basis.EVIDENCE_ABSENT,
            f"No license file has at least {LICENSE_MINIMUM} non-whitespace characters.",
            short,
            context,
        )
    return failed(
        spec,
        Basis.EVIDENCE_ABSENT,
        "No license file was found at the repository root.",
        [Problem("missing", "No license file at the repository root.")],
        context,
    )


def doc_006(spec: RuleSpec, context: AuditContext) -> RuleResult:
    return presence(
        spec,
        context.existing([ROOT, DOCS], names.is_changelog, non_empty=True),
        context,
        found="A changelog is present.",
        absent="No non-empty changelog was found in the root or docs/.",
        message="No non-empty changelog in the root or docs/.",
    )


def doc_007(spec: RuleSpec, context: AuditContext) -> RuleResult:
    return presence(
        spec,
        context.existing([ROOT, DOCS, GITHUB], names.is_contributing, non_empty=True),
        context,
        found="A contribution guide is present.",
        absent="No non-empty contribution guide was found in the root, docs/ or .github/.",
        message="No non-empty contribution guide in the root, docs/ or .github/.",
    )


EVALUATORS: dict[str, Evaluator] = {
    "DOC-001": doc_001,
    "DOC-002": doc_002,
    "DOC-003": doc_003,
    "DOC-004": doc_004,
    "DOC-005": doc_005,
    "DOC-006": doc_006,
    "DOC-007": doc_007,
}
