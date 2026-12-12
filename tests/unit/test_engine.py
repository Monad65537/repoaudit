"""Registry, prerequisite, result and defect handling for the internal rule engine."""

from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

from helpers.audit_helpers import audit, located, result, verdict
from helpers.repo_builder import build
from helpers.secrets_factory import sentinel
from repoaudit.analysis import analyze
from repoaudit.audit import evaluate_context, run_audit
from repoaudit.context import AuditContext, build_context
from repoaudit.engine import REGISTRY, RegistryError, RuleDefectError, build_registry, evaluate_all
from repoaudit.limits import ScanLimits
from repoaudit.models import Basis, Confidence, Finding, Issue, RuleResult, RuleSpec, Status
from repoaudit.paths import validate_root
from repoaudit.rules.base import Evaluator, inconclusive, missing, passed
from repoaudit.rules.catalog import RULES
from repoaudit.scanner import scan
from repoaudit.scoring import ScoringError


@pytest.fixture
def context(tmp_path: Path) -> AuditContext:
    limits = ScanLimits()
    inventory = scan(validate_root(str(tmp_path)), limits)
    return build_context(inventory, analyze(inventory, limits), limits)


@pytest.mark.trace("T-ENG-001")
@pytest.mark.parametrize("status", [Status.FAIL, Status.INCONCLUSIVE, Status.PASS])
def test_engine_resolves_prerequisites_before_dependents(
    context: AuditContext, status: Status
) -> None:
    parent, dependent = RULES[:2]
    calls = []

    def parent_evaluator(spec: RuleSpec, ctx: AuditContext) -> RuleResult:
        calls.append(spec.id)
        if status is Status.FAIL:
            return missing(spec, "Missing.", "No README.", ctx)
        if status is Status.INCONCLUSIVE:
            return inconclusive(spec, (Issue.IO_ERROR,))
        return passed(spec, "Present.")

    def dependent_evaluator(spec: RuleSpec, _: AuditContext) -> RuleResult:
        calls.append(spec.id)
        return passed(spec, "Substantive.")

    dependent_result, parent_result = evaluate_all(
        context,
        rules=(dependent, parent),
        registry={dependent.id: dependent_evaluator, parent.id: parent_evaluator},
    )
    assert parent_result.status is status
    assert dependent_result.status is status
    if status is Status.FAIL:
        assert calls == ["DOC-001"]
        assert dependent_result.basis is Basis.PREREQUISITE_FAILED
        assert dependent_result.summary == "Prerequisite DOC-001 is not satisfied."
        assert [finding.code for finding in dependent_result.findings] == ["DOC-002.prerequisite"]
    elif status is Status.INCONCLUSIVE:
        assert calls == ["DOC-001"]
        assert dependent_result.basis is Basis.PREREQUISITE_INCONCLUSIVE
        assert dependent_result.inconclusive_reasons == ("prerequisite_inconclusive",)
    else:
        assert calls == ["DOC-001", "DOC-002"]
        assert dependent_result.basis is Basis.EVIDENCE_FOUND


@pytest.mark.trace("T-ENG-002")
def test_each_rule_executes_once_and_canonical_results_are_repeatable(
    context: AuditContext,
) -> None:
    calls: list[str] = []

    def evaluate(spec: RuleSpec, _: AuditContext) -> RuleResult:
        calls.append(spec.id)
        return passed(spec, "Satisfied.")

    assert tuple(REGISTRY) == tuple(spec.id for spec in RULES)
    registry = dict.fromkeys(reversed(REGISTRY), evaluate)
    first = evaluate_all(context, registry=registry)
    assert len(first) == 34
    assert tuple(item.spec.id for item in first) == tuple(REGISTRY)
    assert Counter(calls) == dict.fromkeys(REGISTRY, 1)
    assert calls.index("CI-001") < calls.index("TST-004")
    calls.clear()
    assert evaluate_all(context, registry=registry) == first
    assert Counter(calls) == dict.fromkeys(REGISTRY, 1)


@pytest.mark.trace("T-ENG-002")
def test_registry_rejects_missing_duplicate_unknown_and_non_callable_entries() -> None:
    with pytest.raises(RegistryError, match="no evaluator for: DOC-001"):
        build_registry(
            [{rule: evaluator for rule, evaluator in REGISTRY.items() if rule != "DOC-001"}]
        )
    with pytest.raises(RegistryError, match="duplicate evaluator for DOC-001"):
        build_registry([REGISTRY, {"DOC-001": REGISTRY["DOC-001"]}])
    with pytest.raises(RegistryError, match="unknown rules: DOC-999"):
        build_registry([REGISTRY, {"DOC-999": REGISTRY["DOC-001"]}])
    with pytest.raises(RegistryError, match="not callable"):
        build_registry([{"DOC-001": None}])  # type: ignore[dict-item]


@pytest.mark.trace("T-ENG-002")
def test_engine_rejects_an_invalid_registry_and_prerequisite_graph(context: AuditContext) -> None:
    a, b = RULES[:2]
    with pytest.raises(RegistryError, match="does not match"):
        evaluate_all(context, registry={})
    with pytest.raises(RegistryError, match="duplicate rule IDs"):
        evaluate_all(context, rules=(a, a), registry={a.id: REGISTRY[a.id]})
    with pytest.raises(RegistryError, match="unknown prerequisite"):
        evaluate_all(context, rules=(b,), registry={b.id: REGISTRY[b.id]})
    with pytest.raises(RegistryError, match="prerequisite cycle"):
        evaluate_all(
            context,
            rules=(replace(a, prerequisite=b.id), b),
            registry={a.id: REGISTRY[a.id], b.id: REGISTRY[b.id]},
        )


@pytest.mark.trace("T-ENG-003")
def test_defect_aborts_audit_without_preserving_exception_content(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from repoaudit import engine

    payload = sentinel("unexpected").decode()

    def defective(_: RuleSpec, __: AuditContext) -> RuleResult:
        raise RuntimeError(payload)

    registry = dict(REGISTRY)
    registry["DOC-001"] = defective

    def with_defect(context: AuditContext) -> tuple[RuleResult, ...]:
        return engine.evaluate_all(context, registry=registry)

    monkeypatch.setattr("repoaudit.audit.evaluate_all", with_defect)
    with pytest.raises(
        RuleDefectError, match=r"^DOC-001: evaluator raised RuntimeError$"
    ) as caught:
        run_audit(validate_root(str(tmp_path)))
    assert caught.value.rule_id == "DOC-001"
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None
    assert capsys.readouterr() == ("", "")


@pytest.mark.trace("T-ENG-003")
def test_invalid_evaluator_results_are_defects(context: AuditContext) -> None:
    spec = RULES[0]

    def wrong_type(_: RuleSpec, __: AuditContext) -> RuleResult:
        return None  # type: ignore[return-value]

    def wrong_spec(spec: RuleSpec, _: AuditContext) -> RuleResult:
        return passed(replace(spec, title="Altered."), "Satisfied.")

    def wrong_points(spec: RuleSpec, _: AuditContext) -> RuleResult:
        return RuleResult(spec, Status.PASS, Basis.EVIDENCE_FOUND, 0, "Invalid.")

    def failure(code: str, confidence: Confidence) -> Evaluator:
        def evaluate(spec: RuleSpec, _: AuditContext) -> RuleResult:
            finding = Finding(spec.id, code, spec.severity, confidence, "Missing.")
            return RuleResult(
                spec, Status.FAIL, Basis.EVIDENCE_ABSENT, 0, "Missing.", findings=(finding,)
            )

        return evaluate

    for evaluator, message in (
        (wrong_type, "did not return a RuleResult"),
        (wrong_spec, "belongs to a different rule"),
        (wrong_points, "evaluator raised ValueError"),
        (failure("DOC-001.undocumented", spec.confidence), "unknown finding code"),
        (failure("DOC-001.missing", Confidence.HEURISTIC), "metadata does not match"),
    ):
        with pytest.raises(RuleDefectError, match=message):
            evaluate_all(context, rules=(spec,), registry={spec.id: evaluator})


@pytest.mark.trace("T-ENG-003")
def test_only_engine_can_set_a_prerequisite_basis(context: AuditContext) -> None:
    parent, dependent = RULES[:2]

    def premature(spec: RuleSpec, _: AuditContext) -> RuleResult:
        return inconclusive(
            spec, [Issue.PREREQUISITE_INCONCLUSIVE], basis=Basis.PREREQUISITE_INCONCLUSIVE
        )

    with pytest.raises(RuleDefectError, match="only the engine can assign a prerequisite basis"):
        evaluate_all(
            context,
            rules=(parent, dependent),
            registry={
                parent.id: lambda spec, _: passed(spec, "Satisfied."),
                dependent.id: premature,
            },
        )


@pytest.mark.trace("T-SCO-003")
def test_audit_rejects_a_perfect_score_with_an_incomplete_scan(
    context: AuditContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Simulate inconsistent coverage and rule outcomes at the score invariant boundary."""
    perfect = tuple(passed(spec, "Satisfied.") for spec in RULES)
    monkeypatch.setattr("repoaudit.audit.evaluate_all", lambda _: perfect)
    with pytest.raises(ScoringError, match="score of 100 requires a complete scan"):
        evaluate_context(replace(context, scan_complete=False))


@pytest.mark.trace("T-ENG-004")
def test_evidence_and_finding_caps_preserve_locations_and_exact_counts(tmp_path: Path) -> None:
    workflow = "uses: actions/checkout@v4\nrun: curl https://example.invalid/script | sh\n"
    root = build(
        tmp_path / "repo",
        {
            "tests": {f"{name}.py": "" for name in "cba"},
            ".github": {"workflows": {"z.yml": workflow, "a.yml": workflow * 3}},
        },
    )
    outcome = audit(root, limits=ScanLimits(max_evidence_items=1, max_findings_per_rule=2))
    assert result(outcome, "TST-001").evidence == ("tests/a.py", "... and 2 more")
    for rule, suffix, lines in (
        ("CI-003", "unpinned-action", (1, 3)),
        ("CI-004", "pipe-to-shell", (2, 4)),
    ):
        assert located(outcome, rule) == [
            (f"{rule}.{suffix}", ".github/workflows/a.yml", lines[0]),
            (f"{rule}.{suffix}", ".github/workflows/a.yml", lines[1]),
            (f"{rule}.truncated", None, None),
        ]
        assert result(outcome, rule).findings[-1].message == "2 further occurrence(s) not listed."


@pytest.mark.trace("T-ENG-005")
def test_archetypes_and_no_subject_follow_evidence_precedence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    empty, visible, invalid = (
        build(tmp_path / "empty", {}),
        build(tmp_path / "visible", {"README.md": "x", "private": {}}),
        build(tmp_path / "invalid", {"README.md": "long file", "private": {}}),
    )
    result_empty = audit(empty)
    assert verdict(result_empty, "DOC-001") == ("fail", "evidence_absent")
    assert verdict(result_empty, "STR-004") == ("fail", "no_subject")
    assert verdict(result_empty, "STR-006") == ("fail", "no_subject")
    with monkeypatch.context() as faults:
        partial = audit(visible, faults, unlisted=["private"])
    assert verdict(partial, "DOC-001") == ("pass", "evidence_found")
    assert verdict(partial, "STR-004") == ("inconclusive", "evidence_not_inspectable")
    assert verdict(partial, "TST-002") == ("inconclusive", "evidence_not_inspectable")
    assert verdict(partial, "STR-006") == ("pass", "within_threshold")
    with monkeypatch.context() as faults:
        partial = audit(
            invalid, faults, unlisted=["private"], limits=ScanLimits(large_file_bytes=1)
        )
    assert verdict(partial, "STR-004") == ("fail", "violation_found")
