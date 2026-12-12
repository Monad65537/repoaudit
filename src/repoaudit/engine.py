"""The rule engine (SPECIFICATION.md Sections 6.3 and 6.6).

Exactly one evaluator is registered per catalog rule. Each rule is evaluated at most once;
its prerequisite is evaluated first (memoized). Results are returned in catalog order.
An exception raised by an evaluator, or a result that does not belong to the rule, is a
defect in RepoAudit: it is raised as :class:`RuleDefectError` and is never converted into a
status.
"""

from collections.abc import Callable, Mapping, Sequence
from types import MappingProxyType

from repoaudit.context import AuditContext
from repoaudit.models import Basis, Finding, Issue, RuleResult, RuleSpec, Severity, Status
from repoaudit.rules import ci_cd, documentation, maintainability, security, structure, testing
from repoaudit.rules.base import Evaluator, inconclusive
from repoaudit.rules.catalog import RULES
from repoaudit.rules.finding_codes import FINDING_CODES


class RegistryError(ValueError):
    """The evaluator registry does not match the rule catalog."""


class RuleDefectError(RuntimeError):
    """A rule evaluator failed or returned an invalid result (a defect, exit code 2)."""

    def __init__(self, rule_id: str, message: str) -> None:
        super().__init__(f"{rule_id}: {message}")
        self.rule_id = rule_id


_MODULES = (documentation, structure, testing, ci_cd, security, maintainability)


def build_registry(
    sources: Sequence[Mapping[str, Evaluator]], rules: Sequence[RuleSpec] = RULES
) -> Mapping[str, Evaluator]:
    """Merge evaluator tables; reject duplicate, unknown and missing registrations."""
    registry: dict[str, Evaluator] = {}
    for source in sources:
        for rule_id, evaluator in source.items():
            if rule_id in registry:
                raise RegistryError(f"duplicate evaluator for {rule_id}")
            if not callable(evaluator):
                raise RegistryError(f"evaluator for {rule_id} is not callable")
            registry[rule_id] = evaluator
    known = {spec.id for spec in rules}
    if len(known) != len(rules):
        raise RegistryError("duplicate rule IDs in the catalog")
    unknown = sorted(set(registry) - known)
    if unknown:
        raise RegistryError(f"evaluators for unknown rules: {', '.join(unknown)}")
    missing = sorted(known - set(registry))
    if missing:
        raise RegistryError(f"no evaluator for: {', '.join(missing)}")
    return MappingProxyType({spec.id: registry[spec.id] for spec in rules})


REGISTRY: Mapping[str, Evaluator] = build_registry([module.EVALUATORS for module in _MODULES])


def _prerequisite_failed(spec: RuleSpec) -> RuleResult:
    return RuleResult(
        spec=spec,
        status=Status.FAIL,
        basis=Basis.PREREQUISITE_FAILED,
        points=0,
        summary=f"Prerequisite {spec.prerequisite} is not satisfied.",
        findings=(
            Finding(
                rule_id=spec.id,
                code=f"{spec.id}.prerequisite",
                severity=spec.severity,
                confidence=spec.confidence,
                message=f"Prerequisite {spec.prerequisite} is not satisfied.",
            ),
        ),
    )


def evaluate_all(
    context: AuditContext,
    *,
    rules: Sequence[RuleSpec] = RULES,
    registry: Mapping[str, Evaluator] = REGISTRY,
) -> tuple[RuleResult, ...]:
    """Evaluate every rule once and return the results in catalog order."""
    specs = {spec.id: spec for spec in rules}
    if len(specs) != len(rules):
        raise RegistryError("duplicate rule IDs in the catalog")
    if set(registry) != set(specs):
        raise RegistryError("the registry does not match the catalog")
    results: dict[str, RuleResult] = {}
    in_progress: set[str] = set()

    def run(rule_id: str) -> RuleResult:
        if rule_id in results:
            return results[rule_id]
        if rule_id in in_progress:
            raise RegistryError(f"prerequisite cycle through {rule_id}")
        spec = specs[rule_id]
        in_progress.add(rule_id)
        result = _evaluate(spec, context, registry, run)
        in_progress.remove(rule_id)
        results[rule_id] = result
        return result

    for spec in rules:
        run(spec.id)
    return tuple(results[spec.id] for spec in rules)


def _evaluate(
    spec: RuleSpec,
    context: AuditContext,
    registry: Mapping[str, Evaluator],
    run: Callable[[str], RuleResult],
) -> RuleResult:
    if spec.prerequisite is not None:
        if spec.prerequisite not in registry:
            raise RegistryError(f"{spec.id} names an unknown prerequisite")
        prerequisite = run(spec.prerequisite)
        if prerequisite.status is Status.FAIL:
            return _prerequisite_failed(spec)
        if prerequisite.status is Status.INCONCLUSIVE:
            return inconclusive(
                spec,
                [Issue.PREREQUISITE_INCONCLUSIVE],
                f"Prerequisite {spec.prerequisite} could not be decided.",
                basis=Basis.PREREQUISITE_INCONCLUSIVE,
            )
    try:
        result = registry[spec.id](spec, context)
    except Exception as error:  # noqa: BLE001  # Sanitize every unexpected evaluator exception.
        defect = f"evaluator raised {type(error).__name__}"
    else:
        _validate_result(spec, result)
        return result
    # Raise after leaving the handler so the original exception and content are not chained.
    raise RuleDefectError(spec.id, defect)


def _validate_result(spec: RuleSpec, result: RuleResult) -> None:
    if not isinstance(result, RuleResult):
        raise RuleDefectError(spec.id, "evaluator did not return a RuleResult")
    if result.spec != spec:
        raise RuleDefectError(spec.id, "result belongs to a different rule")
    if result.basis in (Basis.PREREQUISITE_FAILED, Basis.PREREQUISITE_INCONCLUSIVE):
        raise RuleDefectError(spec.id, "only the engine can assign a prerequisite basis")
    codes = FINDING_CODES.get(spec.id)
    for finding in result.findings:
        if codes is not None and finding.code not in codes:
            raise RuleDefectError(spec.id, "unknown finding code")
        severity = (
            Severity.INFO if finding.code.endswith((".no-subject", ".truncated")) else spec.severity
        )
        if finding.severity is not severity or finding.confidence is not spec.confidence:
            raise RuleDefectError(spec.id, "finding metadata does not match the rule")
