"""Testing rules TST-001 to TST-005 (SPECIFICATION.md Section 7.4)."""

from repoaudit.context import ROOT, AuditContext, Evidence
from repoaudit.facts import names
from repoaudit.facts.ci import COVERAGE_MARKERS, any_match
from repoaudit.facts.manifests import ConfigFacts
from repoaudit.models import Basis, RuleResult, RuleSpec
from repoaudit.paths import name_key
from repoaudit.rules.base import (
    Evaluator,
    Problem,
    display_list,
    failed,
    inconclusive,
    passed,
    presence,
)

TESTS = ("tests",)
GITHUB = (".github",)


def tst_001(spec: RuleSpec, context: AuditContext) -> RuleResult:
    if context.test_files:
        return passed(
            spec,
            f"{len(context.test_files)} test file(s) found.",
            display_list(context.test_files, context),
        )
    coverage = context.coverage
    issues = (*coverage.tree_issues(), *coverage.content_gap_issues(names.is_test))
    if issues:
        return inconclusive(spec, issues)
    return failed(
        spec,
        Basis.EVIDENCE_ABSENT,
        "No test files were found.",
        [Problem("missing", "No test files in the repository.")],
        context,
    )


def tst_002(spec: RuleSpec, context: AuditContext) -> RuleResult:
    coverage = context.coverage
    issues = (*coverage.tree_issues(), *coverage.content_gap_issues(names.is_source))
    if issues:
        return inconclusive(spec, issues)
    tests, sources = len(context.test_files), len(context.source_files)
    required = max(1, -(-sources // 10))
    summary = f"{tests} test file(s) for {sources} non-test source file(s)"
    if tests >= 1 and tests * 10 >= sources:
        return passed(spec, f"{summary}; at least {required} required.")
    return failed(
        spec,
        Basis.THRESHOLD_NOT_MET,
        f"{summary}; at least {required} required.",
        [
            Problem(
                "low-ratio",
                f"T={tests}, S={sources}; at least {required} test file(s) required.",
            )
        ],
        context,
    )


def _pytest_configured(facts: ConfigFacts) -> bool:
    return facts.has_table("tool.pytest.ini_options") or facts.has_table("tool.pytest")


def tst_003(spec: RuleSpec, context: AuditContext) -> RuleResult:
    builtin = names.BUILTIN_TEST_RUNNER_MANIFESTS
    evidence = Evidence.combine(
        [
            context.existing([ROOT], names.is_test_config),
            context.existing([TESTS], lambda name: name_key(name) == names.CONFTEST),
            context.existing([ROOT], lambda name: name_key(name) in builtin),
            context.config_evidence(names.PYPROJECT, _pytest_configured),
            context.config_evidence(names.SETUP_CFG, lambda f: f.has_table("tool:pytest")),
            context.config_evidence(names.PACKAGE_JSON, lambda f: f.test_script),
        ]
    )
    return presence(
        spec,
        evidence,
        context,
        found="Test runner configuration is present.",
        absent="No test runner configuration was found.",
        message="No test runner configuration in the repository root.",
    )


def tst_004(spec: RuleSpec, context: AuditContext) -> RuleResult:
    return presence(
        spec,
        context.ci_evidence(lambda facts: facts.runs_tests),
        context,
        found="A test-command pattern was found in CI files.",
        absent="No test-command pattern was found in CI files.",
        message="No test command found in CI files.",
    )


def _coverage_lines(context: AuditContext) -> Evidence:
    """Root files whose non-comment lines are searched for coverage markers."""
    found = []
    issues = []
    candidates = context.root_candidates(names.is_coverage_line_file)
    unusable = {item.path for item in context.configs if not item.parsed}
    for entry in candidates.files:
        if entry.path in unusable:
            continue  # Structured files contribute line evidence only after a successful parse.
        text, issue = context.text(entry.path)
        if text is None:
            issues.append(issue)
        elif any_match(text, COVERAGE_MARKERS):
            found.append(entry.path)
    return Evidence(tuple(found), (*candidates.issues, *issues))  # type: ignore[arg-type]


def tst_005(spec: RuleSpec, context: AuditContext) -> RuleResult:
    evidence = Evidence.combine(
        [
            context.existing([ROOT], names.is_coverage_config),
            context.existing([GITHUB], lambda name: names.is_coverage_config(name, in_github=True)),
            context.config_evidence(names.PYPROJECT, lambda f: f.has_table("tool.coverage")),
            context.config_evidence(names.SETUP_CFG, lambda f: f.coverage_section),
            context.config_evidence(names.TOX_INI, lambda f: f.coverage_section),
            context.config_evidence(
                names.PACKAGE_JSON,
                lambda f: f.has_table("nyc") or f.has_table("c8") or f.jest_coverage,
            ),
            context.ci_evidence(lambda facts: facts.measures_coverage),
            _coverage_lines(context),
        ]
    )
    return presence(
        spec,
        evidence,
        context,
        found="Test coverage measurement is configured.",
        absent="No test coverage configuration was found.",
        message="No coverage configuration or coverage command found.",
    )


EVALUATORS: dict[str, Evaluator] = {
    "TST-001": tst_001,
    "TST-002": tst_002,
    "TST-003": tst_003,
    "TST-004": tst_004,
    "TST-005": tst_005,
}
