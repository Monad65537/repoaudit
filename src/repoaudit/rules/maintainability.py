"""Maintainability rules MNT-001 to MNT-006 (SPECIFICATION.md Section 7.4)."""

from repoaudit.context import ROOT, AuditContext, Evidence
from repoaudit.facts import names
from repoaudit.facts.ci import text_lines
from repoaudit.facts.manifests import LINTER_SECTIONS, LINTER_TABLES, TYPE_CHECKER_TABLES
from repoaudit.models import Basis, Classification, Issue, RuleResult, RuleSpec
from repoaudit.paths import name_key
from repoaudit.rules.base import (
    Evaluator,
    Problem,
    failed,
    inconclusive,
    no_subject,
    passed,
    presence,
)

HUSKY = (".husky",)


def mnt_001(spec: RuleSpec, context: AuditContext) -> RuleResult:
    evidence = Evidence.combine(
        [
            context.existing([ROOT], names.is_linter_config),
            context.config_evidence(
                names.PYPROJECT, lambda f: any(f.has_table(f"tool.{key}") for key in LINTER_TABLES)
            ),
            context.config_evidence(
                names.SETUP_CFG, lambda f: any(f.has_table(s) for s in LINTER_SECTIONS)
            ),
            context.config_evidence(
                names.TOX_INI, lambda f: any(f.has_table(s) for s in LINTER_SECTIONS)
            ),
            context.config_evidence(
                names.PACKAGE_JSON, lambda f: f.has_table("eslintConfig") or f.has_table("prettier")
            ),
        ]
    )
    return presence(
        spec,
        evidence,
        context,
        found="A linter or formatter is configured.",
        absent="No linter or formatter configuration was found.",
        message="No linter or formatter configuration in the repository root.",
    )


def mnt_002(spec: RuleSpec, context: AuditContext) -> RuleResult:
    return presence(
        spec,
        context.existing([ROOT], lambda name: name_key(name) == names.EDITORCONFIG, non_empty=True),
        context,
        found="An EditorConfig file is present.",
        absent="No non-empty .editorconfig file was found at the repository root.",
        message="No non-empty .editorconfig at the repository root.",
    )


def mnt_003(spec: RuleSpec, context: AuditContext) -> RuleResult:
    evidence = context.existing([ROOT], names.is_pre_commit_config) + context.existing(
        [HUSKY], lambda _: True
    )
    return presence(
        spec,
        evidence,
        context,
        found="A pre-commit hook framework is configured.",
        absent="No pre-commit hook configuration was found.",
        message="No pre-commit, lefthook or husky configuration.",
    )


def requirements_pinned(text: str) -> bool:
    """Every requirement line pins with ``==`` or ``===``, and there is at least one."""
    requirements = [
        line
        for raw in text_lines(text)
        if (line := raw.strip()) and not line.startswith(("#", "-"))
    ]
    return bool(requirements) and all("==" in line for line in requirements)


def mnt_004(spec: RuleSpec, context: AuditContext) -> RuleResult:
    evidence = context.existing([ROOT], names.is_lockfile, non_empty=True)
    requirements = context.root_candidates(names.is_requirements_file)
    found = []
    issues: list[Issue] = list(requirements.issues)
    for entry in requirements.files:
        text, issue = context.text(entry.path)
        if text is None:
            issues.append(issue)  # type: ignore[arg-type]
        elif requirements_pinned(text):
            found.append(entry.path)
    return presence(
        spec,
        evidence + Evidence(tuple(found), tuple(issues)),
        context,
        found="Dependency versions are locked.",
        absent="No lockfile or fully pinned requirements file was found.",
        message="No lockfile or fully pinned requirements file at the repository root.",
    )


def mnt_005(spec: RuleSpec, context: AuditContext) -> RuleResult:
    limit = context.limits.max_source_lines
    problems: list[Problem] = []
    issues: list[Issue] = []
    subjects = 0
    for path in (*context.test_files, *context.source_files):
        item = context.analysis.file(path)
        if item is None:  # pragma: no cover - every regular file is analyzed
            raise RuntimeError("a source file was not analyzed")
        if item.classification is Classification.BINARY:
            continue  # binary files are out of scope (Section 6.7)
        subjects += 1
        if item.classification is Classification.UNREAD:
            issues.append(Issue.from_skip(item.skip_reason))  # type: ignore[arg-type]
        elif item.line_count is not None and item.line_count > limit:
            problems.append(Problem("long-file", f"File has {item.line_count} lines.", path))
    if problems:
        return failed(
            spec,
            Basis.VIOLATION_FOUND,
            f"{len(problems)} source file(s) exceed {limit} lines.",
            problems,
            context,
        )
    coverage = context.coverage
    issues.extend(coverage.tree_issues())
    issues.extend(coverage.content_gap_issues(names.is_source))
    if issues:
        return inconclusive(spec, issues)
    if not subjects:
        return no_subject(
            spec, "The repository contains no source files.", "No source files to check.", context
        )
    return passed(spec, f"No source file exceeds {limit} lines.")


def mnt_006(spec: RuleSpec, context: AuditContext) -> RuleResult:
    evidence = Evidence.combine(
        [
            context.existing([ROOT], names.is_type_checker_config),
            context.existing([ROOT], names.is_typed_language_manifest),
            context.config_evidence(
                names.PYPROJECT,
                lambda f: any(f.has_table(f"tool.{key}") for key in TYPE_CHECKER_TABLES),
            ),
            context.config_evidence(names.SETUP_CFG, lambda f: f.has_table("mypy")),
        ]
    )
    return presence(
        spec,
        evidence,
        context,
        found="Static type checking is configured.",
        absent="No static type checker configuration was found.",
        message="No type checker configuration or typed-language manifest.",
    )


EVALUATORS: dict[str, Evaluator] = {
    "MNT-001": mnt_001,
    "MNT-002": mnt_002,
    "MNT-003": mnt_003,
    "MNT-004": mnt_004,
    "MNT-005": mnt_005,
    "MNT-006": mnt_006,
}
