"""Allowlisted conversion to the public report shape (SPECIFICATION.md Section 9)."""

from collections.abc import Iterator
from typing import TypedDict

from repoaudit import __version__
from repoaudit.audit import AuditOutcome
from repoaudit.constants import REPORT_SCHEMA_VERSION, TOOL_NAME
from repoaudit.models import Finding, Status
from repoaudit.paths import RelPath
from repoaudit.rules.catalog import CATEGORIES
from repoaudit.threshold import threshold_met

DISCLAIMER = (
    "This score reflects conformance to RepoAudit's documented hygiene rules only. It is not a "
    "measure of software quality, correctness or security. Security-related results are "
    "heuristic signals, not verified vulnerabilities; a passing result does not prove the "
    "absence of secrets or vulnerabilities."
)

_LIMITATIONS = (
    "L1. Heuristics can produce false positives and false negatives.",
    "L2. Secret detection covers only the documented patterns.",
    "L3. The scan covers the working tree, including untracked and ignored files, and excludes "
    "Git history and the index.",
    "L4. CI inspection uses line patterns. YAML structure and workflow execution are outside "
    "its scope.",
    "L5. Directory-name exclusions can omit legitimate source directories.",
    "L6. Only the documented filename and test conventions are recognized.",
    "L7. Content reachable only through links is outside the scan.",
    "L8. Binary files are outside content inspection. Unsupported encodings provide raw-byte "
    "secret matching and line counts only.",
    "L16. Filenames appear in escaped form and can disclose secrets embedded in names.",
)


class Tool(TypedDict):
    name: str
    version: str


class Target(TypedDict):
    name: str
    vcs: str | None


class Summary(TypedDict):
    score: int
    max_score: int
    inconclusive_points: int
    score_upper_bound: int
    threshold: float | None
    threshold_met: bool | None
    scan_complete: bool
    rules_total: int
    rules_passed: int
    rules_failed: int
    rules_inconclusive: int


class Excluded(TypedDict):
    path: str
    group: str


class Skipped(TypedDict):
    path: str
    reason: str
    detail: str | None


class ScanDiagnostic(TypedDict):
    code: str
    path: str
    detail: str | None


class Scan(TypedDict):
    complete: bool
    incomplete_reasons: list[str]
    statistics: dict[str, int]
    limits: dict[str, int]
    excluded: list[Excluded]
    skipped: list[Skipped]
    skipped_total: int
    diagnostics: list[ScanDiagnostic]


class Category(TypedDict):
    id: str
    title: str
    score: int
    max_points: int
    inconclusive_points: int
    rules_passed: int
    rules_failed: int
    rules_inconclusive: int


class Rule(TypedDict):
    id: str
    category: str
    title: str
    weight: int
    status: str
    basis: str
    points: int
    archetype: str
    confidence: str
    prerequisite: str | None
    summary: str
    evidence: list[str]
    inconclusive_reasons: list[str]
    recommendation: str | None


class ReportFinding(TypedDict):
    id: str
    rule_id: str
    code: str
    severity: str
    confidence: str
    path: str | None
    line: int | None
    message: str


class Recommendation(TypedDict):
    rule_id: str
    status: str
    points_available: int
    text: str


class Report(TypedDict):
    schema_version: str
    tool: Tool
    target: Target
    summary: Summary
    scan: Scan
    categories: list[Category]
    rules: list[Rule]
    findings: list[ReportFinding]
    recommendations: list[Recommendation]
    limitations: list[str]
    disclaimer: str


def _summary(outcome: AuditOutcome, threshold: float | None) -> Summary:
    card = outcome.scores
    return {
        "score": card.score,
        "max_score": card.max_score,
        "inconclusive_points": card.inconclusive_points,
        "score_upper_bound": card.upper_bound,
        "threshold": threshold,
        "threshold_met": None if threshold is None else threshold_met(card.score, threshold),
        "scan_complete": outcome.scan_complete,
        "rules_total": len(outcome.results),
        "rules_passed": sum(item.passed for item in card.categories),
        "rules_failed": sum(item.failed for item in card.categories),
        "rules_inconclusive": sum(item.inconclusive for item in card.categories),
    }


def _scan(outcome: AuditOutcome) -> Scan:
    scan, read, limits = outcome.scan_statistics, outcome.read_statistics, outcome.limits
    return {
        "complete": outcome.scan_complete,
        "incomplete_reasons": [reason.value for reason in outcome.incomplete_reasons],
        "statistics": {
            "directories_listed": scan.directories_listed,
            "files_seen": scan.files_seen,
            "files_read": read.files_read,
            "bytes_read": read.bytes_read,
            "binary_files": read.binary_files,
            "links_skipped": scan.links_skipped,
            "special_files_skipped": scan.special_files_skipped,
            "directories_excluded": scan.directories_excluded,
        },
        "limits": {
            "max_depth": limits.max_depth,
            "max_entries": limits.max_entries,
            "max_directory_entries": limits.max_directory_entries,
            "max_file_bytes": limits.max_file_bytes,
            "max_total_read_bytes": limits.max_total_read_bytes,
            "binary_sniff_bytes": limits.binary_sniff_bytes,
            "max_secret_hits_per_file": limits.max_secret_hits_per_file,
            "max_findings_per_rule": limits.max_findings_per_rule,
            "max_evidence_items": limits.max_evidence_items,
            "max_listed_skips": limits.max_listed_skips,
            "large_file_bytes": limits.large_file_bytes,
            "max_source_lines": limits.max_source_lines,
        },
        "excluded": [
            {"path": item.path.display(), "group": item.group.value}
            for item in sorted(outcome.excluded, key=lambda item: item.path)
        ],
        "skipped": [
            {"path": item.path.display(), "reason": item.reason.value, "detail": item.detail}
            for item in sorted(outcome.skips, key=lambda item: item.sort_key)[
                : limits.max_listed_skips
            ]
        ],
        "skipped_total": len(outcome.skips),
        "diagnostics": [
            {
                "code": item.code.value,
                "path": item.path.display(),
                "detail": item.detail if item.line is None else f"{item.detail} (line {item.line})",
            }
            for item in sorted(outcome.diagnostics, key=lambda item: (item.path, item.code))
        ],
    }


def _categories(outcome: AuditOutcome) -> list[Category]:
    return [
        {
            "id": category.id.value,
            "title": category.title,
            "score": score.score,
            "max_points": score.max_points,
            "inconclusive_points": score.inconclusive_points,
            "rules_passed": score.passed,
            "rules_failed": score.failed,
            "rules_inconclusive": score.inconclusive,
        }
        for category, score in zip(CATEGORIES, outcome.scores.categories, strict=True)
    ]


def _rules(outcome: AuditOutcome) -> list[Rule]:
    return [
        {
            "id": result.spec.id,
            "category": result.spec.category.value,
            "title": result.spec.title,
            "weight": result.spec.weight,
            "status": result.status.value,
            "basis": result.basis.value,
            "points": result.points,
            "archetype": result.spec.archetype.value,
            "confidence": result.spec.confidence.value,
            "prerequisite": result.spec.prerequisite,
            "summary": result.summary,
            "evidence": list(result.evidence),
            "inconclusive_reasons": list(result.inconclusive_reasons),
            "recommendation": None if result.status is Status.PASS else result.spec.recommendation,
        }
        for result in outcome.results
    ]


def _ordered_findings(outcome: AuditOutcome) -> Iterator[Finding]:
    for result in outcome.results:
        yield from sorted(
            result.findings,
            key=lambda item: (
                item.path is not None,
                item.path or RelPath(),
                item.line or 0,
                item.code,
            ),
        )


def _findings(outcome: AuditOutcome) -> list[ReportFinding]:
    return [
        {
            "id": f"F{number:04d}",
            "rule_id": finding.rule_id,
            "code": finding.code,
            "severity": finding.severity.value,
            "confidence": finding.confidence.value,
            "path": None if finding.path is None else finding.path.display(),
            "line": finding.line,
            "message": finding.message,
        }
        for number, finding in enumerate(_ordered_findings(outcome), 1)
    ]


def _recommendations(outcome: AuditOutcome) -> list[Recommendation]:
    ordered = sorted(enumerate(outcome.results), key=lambda item: (-item[1].spec.weight, item[0]))
    return [
        {
            "rule_id": result.spec.id,
            "status": result.status.value,
            "points_available": result.spec.weight,
            "text": result.spec.recommendation,
        }
        for _, result in ordered
        if result.status is not Status.PASS
    ]


def build_report(outcome: AuditOutcome, threshold: float | None) -> Report:
    """Convert only the documented report fields. Renderers never receive audit internals."""
    limitations = list(_LIMITATIONS)
    if not outcome.scan_complete:
        limitations.append("Some evidence could not be inspected. The score is a lower bound.")
    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "tool": {"name": TOOL_NAME, "version": __version__},
        "target": {"name": outcome.target_name, "vcs": outcome.vcs},
        "summary": _summary(outcome, threshold),
        "scan": _scan(outcome),
        "categories": _categories(outcome),
        "rules": _rules(outcome),
        "findings": _findings(outcome),
        "recommendations": _recommendations(outcome),
        "limitations": limitations,
        "disclaimer": DISCLAIMER,
    }
