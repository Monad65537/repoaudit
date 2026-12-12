"""Helpers that build valid rule results (SPECIFICATION.md Sections 6.1 and 6.2).

Evaluators are pure functions ``(spec, context) -> RuleResult``. These helpers apply the
archetype semantics uniformly, cap findings and evidence (Section 5.7), and keep messages
to fixed templates: repository-derived text enters a result only as a ``RelPath``.
"""

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from repoaudit.models import (
    Basis,
    Finding,
    Issue,
    RuleResult,
    RuleSpec,
    Severity,
    Status,
    ordered_issues,
)
from repoaudit.paths import RelPath

if TYPE_CHECKING:
    from repoaudit.context import AuditContext, Evidence

Evaluator = Callable[[RuleSpec, "AuditContext"], RuleResult]


@dataclass(frozen=True, slots=True)
class Problem:
    """A finding before it is attached to a rule: suffix, message and location."""

    code: str
    message: str
    path: RelPath | None = None
    line: int | None = None

    def sort_key(self) -> tuple[bool, RelPath, int, str]:
        return (self.path is not None, self.path or RelPath(), self.line or 0, self.code)


def display_list(paths: Iterable[RelPath], context: "AuditContext") -> tuple[str, ...]:
    """Display paths, capped at ``max_evidence_items`` with an "and N more" item."""
    items = [path.display() for path in sorted(set(paths))]
    limit = context.limits.max_evidence_items
    if len(items) > limit:
        return (*items[:limit], f"... and {len(items) - limit} more")
    return tuple(items)


def passed(
    spec: RuleSpec, summary: str, evidence: Sequence[str] = (), *, basis: Basis | None = None
) -> RuleResult:
    default = {
        "presence": Basis.EVIDENCE_FOUND,
        "absence": Basis.NO_VIOLATION,
        "measurement": Basis.WITHIN_THRESHOLD,
    }[spec.archetype.value]
    return RuleResult(
        spec=spec,
        status=Status.PASS,
        basis=basis or default,
        points=spec.weight,
        summary=summary,
        evidence=tuple(evidence),
    )


def failed(
    spec: RuleSpec,
    basis: Basis,
    summary: str,
    problems: Sequence[Problem],
    context: "AuditContext",
    *,
    evidence: Sequence[str] = (),
    unlocated: int = 0,
    severity: Severity | None = None,
) -> RuleResult:
    """A ``fail`` result. Findings are sorted and capped at ``max_findings_per_rule``; the
    remainder (plus ``unlocated`` additional occurrences) is summarized in one
    ``<RULE>.truncated`` finding of severity ``info``."""
    ordered = sorted(problems, key=Problem.sort_key)
    limit = context.limits.max_findings_per_rule
    kept, remaining = ordered[:limit], len(ordered) - min(len(ordered), limit) + unlocated
    findings = [
        Finding(
            rule_id=spec.id,
            code=f"{spec.id}.{problem.code}",
            severity=severity or spec.severity,
            confidence=spec.confidence,
            message=problem.message,
            path=problem.path,
            line=problem.line,
        )
        for problem in kept
    ]
    if remaining:
        findings.append(
            Finding(
                rule_id=spec.id,
                code=f"{spec.id}.truncated",
                severity=Severity.INFO,
                confidence=spec.confidence,
                message=f"{remaining} further occurrence(s) not listed.",
            )
        )
    return RuleResult(
        spec=spec,
        status=Status.FAIL,
        basis=basis,
        points=0,
        summary=summary,
        evidence=tuple(evidence),
        findings=tuple(findings),
    )


def missing(spec: RuleSpec, summary: str, message: str, context: "AuditContext") -> RuleResult:
    """A presence rule whose evidence is confirmed absent."""
    return failed(spec, Basis.EVIDENCE_ABSENT, summary, [Problem("missing", message)], context)


def no_subject(spec: RuleSpec, summary: str, message: str, context: "AuditContext") -> RuleResult:
    return failed(
        spec,
        Basis.NO_SUBJECT,
        summary,
        [Problem("no-subject", message)],
        context,
        severity=Severity.INFO,
    )


def inconclusive(
    spec: RuleSpec,
    issues: Iterable[Issue],
    summary: str = "The evidence for this rule could not be fully inspected.",
    *,
    basis: Basis = Basis.EVIDENCE_NOT_INSPECTABLE,
) -> RuleResult:
    reasons = ordered_issues(issues)
    if not reasons:
        raise ValueError("an inconclusive result requires at least one issue")
    return RuleResult(
        spec=spec,
        status=Status.INCONCLUSIVE,
        basis=basis,
        points=0,
        summary=summary,
        inconclusive_reasons=tuple(reason.value for reason in reasons),
    )


def presence(
    spec: RuleSpec,
    evidence: "Evidence",
    context: "AuditContext",
    *,
    found: str,
    absent: str,
    message: str,
) -> RuleResult:
    """The presence archetype applied to collected evidence (Section 6.2)."""
    if evidence.found:
        return passed(spec, found, display_list(evidence.found, context))
    if evidence.issues:
        return inconclusive(spec, evidence.issues)
    return missing(spec, absent, message, context)
