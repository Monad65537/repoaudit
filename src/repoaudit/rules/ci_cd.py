"""CI/CD rules CI-001 to CI-005 (SPECIFICATION.md Sections 7.4 and 7.6)."""

from collections.abc import Callable

from repoaudit.context import ROOT, AuditContext, Evidence
from repoaudit.facts import names
from repoaudit.facts.ci import CiLineFacts
from repoaudit.models import Basis, Issue, RuleResult, RuleSpec
from repoaudit.rules.base import (
    Evaluator,
    Problem,
    display_list,
    failed,
    inconclusive,
    passed,
    presence,
)


def ci_001(spec: RuleSpec, context: AuditContext) -> RuleResult:
    found = tuple(item.path for item in context.ci_files if item.size > 0)
    return presence(
        spec,
        Evidence(found, context.ci_candidates.issues),
        context,
        found="CI configuration is present.",
        absent="No non-empty CI configuration file was found.",
        message="No non-empty CI configuration file.",
    )


def ci_002(spec: RuleSpec, context: AuditContext) -> RuleResult:
    return presence(
        spec,
        context.ci_evidence(lambda facts: facts.runs_static_analysis),
        context,
        found="A static-analysis command pattern was found in CI files.",
        absent="No static-analysis command pattern was found in CI files.",
        message="No static-analysis command found in CI files.",
    )


def _ci_absence(
    observations: Callable[[CiLineFacts], tuple[tuple[int, ...], int]],
    code: str,
    message: str,
    what: str,
) -> Evaluator:
    def evaluate(spec: RuleSpec, context: AuditContext) -> RuleResult:
        problems: list[Problem] = []
        total = 0
        limit = context.limits.max_findings_per_rule
        issues: list[Issue] = list(context.ci_candidates.issues)
        for item in context.ci_files:
            if item.facts is None:
                issues.append(item.issue)  # type: ignore[arg-type]
                continue
            lines, count = observations(item.facts)
            total += count
            remaining = limit - len(problems)
            problems.extend(Problem(code, message, item.path, line) for line in lines[:remaining])
        if total:
            return failed(
                spec,
                Basis.VIOLATION_FOUND,
                f"{total} {what} found in CI files.",
                problems,
                context,
                unlocated=total - len(problems),
            )
        if issues:
            return inconclusive(spec, issues)
        if not context.ci_files:  # guaranteed by the CI-001 prerequisite
            raise RuntimeError("CI rule evaluated without any CI files")
        return passed(
            spec,
            f"No {what} found in CI files.",
            display_list([item.path for item in context.ci_files], context),
        )

    return evaluate


ci_003 = _ci_absence(
    lambda facts: (facts.unpinned_reference_lines, facts.unpinned_reference_count),
    "unpinned-action",
    "Action reference is not pinned to a commit SHA.",
    "unpinned action reference(s)",
)
ci_004 = _ci_absence(
    lambda facts: (facts.pipe_to_shell_lines, facts.pipe_to_shell_count),
    "pipe-to-shell",
    "Remote script is piped into a shell.",
    "pipe-to-shell command(s)",
)


def ci_005(spec: RuleSpec, context: AuditContext) -> RuleResult:
    evidence = context.ci_evidence(lambda facts: facts.builds_or_releases) + context.existing(
        [ROOT], names.is_release_config
    )
    return presence(
        spec,
        evidence,
        context,
        found="A build or release configuration or command pattern was found.",
        absent="No build or release automation was found.",
        message="No build or release step in CI and no release configuration.",
    )


EVALUATORS: dict[str, Evaluator] = {
    "CI-001": ci_001,
    "CI-002": ci_002,
    "CI-003": ci_003,
    "CI-004": ci_004,
    "CI-005": ci_005,
}
