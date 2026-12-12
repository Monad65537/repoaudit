"""The internal audit pipeline: scan, analyze, build the context, evaluate, score."""

from collections.abc import Callable
from dataclasses import dataclass

from repoaudit.analysis import ReaderFactory, analyze
from repoaudit.constants import MAX_SCORE
from repoaudit.context import AuditContext, build_context
from repoaudit.engine import evaluate_all
from repoaudit.limits import DEFAULT_LIMITS, ScanLimits
from repoaudit.models import (
    Diagnostic,
    Exclusion,
    Inventory,
    ReadStatistics,
    RuleResult,
    ScanStatistics,
    Skip,
    SkipReason,
)
from repoaudit.paths import ScanRoot, escape_text, normalize_name
from repoaudit.reader import FileReader
from repoaudit.scanner import scan
from repoaudit.scoring import ScoreCard, ScoringError, compute_scores


@dataclass(frozen=True, slots=True)
class AuditOutcome:
    """Everything a report needs. Contains no file content and no absolute path."""

    results: tuple[RuleResult, ...]
    scores: ScoreCard
    scan_complete: bool
    incomplete_reasons: tuple[SkipReason, ...]
    diagnostics: tuple[Diagnostic, ...]
    target_name: str
    vcs: str | None
    limits: ScanLimits
    scan_statistics: ScanStatistics
    read_statistics: ReadStatistics
    excluded: tuple[Exclusion, ...]
    skips: tuple[Skip, ...]


def evaluate_context(context: AuditContext) -> tuple[tuple[RuleResult, ...], ScoreCard]:
    results = evaluate_all(context)
    scores = compute_scores(results)
    if scores.score == MAX_SCORE and not context.scan_complete:
        raise ScoringError("I4: a score of 100 requires a complete scan")
    return results, scores


def run_audit(
    root: ScanRoot,
    limits: ScanLimits = DEFAULT_LIMITS,
    *,
    reader_factory: ReaderFactory = FileReader,
    scanner: Callable[[ScanRoot, ScanLimits], Inventory] = scan,
) -> AuditOutcome:
    """Run the library audit and return only report-facing values."""
    inventory = scanner(root, limits)
    analysis = analyze(inventory, limits, reader_factory=reader_factory)
    context = build_context(inventory, analysis, limits)
    results, scores = evaluate_context(context)
    return AuditOutcome(
        results=results,
        scores=scores,
        scan_complete=context.scan_complete,
        incomplete_reasons=context.incomplete_reasons,
        diagnostics=context.diagnostics,
        target_name=escape_text(normalize_name(inventory.root.name)),
        vcs=inventory.vcs,
        limits=limits,
        scan_statistics=inventory.statistics,
        read_statistics=analysis.statistics,
        excluded=inventory.excluded,
        skips=tuple(sorted((*inventory.skips, *analysis.read_skips), key=lambda s: s.sort_key)),
    )
