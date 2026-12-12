"""Score arithmetic and validation with independent literal weights and maxima."""

from dataclasses import replace
from itertools import product

import pytest

from repoaudit.models import Archetype, Basis, Finding, RuleResult, RuleSpec, Status
from repoaudit.rules.catalog import RULES
from repoaudit.scoring import ScoringError, compute_scores

WEIGHTS = (
    (4, 2, 3, 3, 4, 2, 2),
    (3, 4, 2, 2, 2, 2),
    (6, 4, 4, 4, 2),
    (5, 3, 3, 2, 2),
    (4, 8, 4, 2, 2),
    (3, 1, 1, 2, 2, 1),
)
MAXIMA = (20, 15, 20, 15, 20, 10)
_BASES = {
    Archetype.PRESENCE: (Basis.EVIDENCE_FOUND, Basis.EVIDENCE_ABSENT),
    Archetype.ABSENCE: (Basis.NO_VIOLATION, Basis.VIOLATION_FOUND),
    Archetype.MEASUREMENT: (Basis.WITHIN_THRESHOLD, Basis.THRESHOLD_NOT_MET),
}
_STATUSES = (Status.PASS, Status.FAIL, Status.INCONCLUSIVE)


def _result(spec: RuleSpec, state: Status) -> RuleResult:
    if state is Status.PASS:
        return RuleResult(spec, state, _BASES[spec.archetype][0], spec.weight, "Passed.")
    if state is Status.FAIL:
        finding = Finding(
            spec.id, f"{spec.id}.synthetic", spec.severity, spec.confidence, "Failed."
        )
        return RuleResult(spec, state, _BASES[spec.archetype][1], 0, "Failed.", findings=(finding,))
    return RuleResult(
        spec,
        state,
        Basis.EVIDENCE_NOT_INSPECTABLE,
        0,
        "Undecided.",
        inconclusive_reasons=("io_error",),
    )


@pytest.mark.trace("T-SCO-002")
def test_category_and_overall_scores_use_only_passed_and_inconclusive_weights() -> None:
    passed = {"DOC-001", "STR-006", "TST-001", "CI-004", "SEC-001", "MNT-001"}
    inconclusive = {"DOC-005", "STR-001", "TST-002", "CI-005", "SEC-002", "MNT-005"}
    results = [
        _result(
            spec,
            Status.PASS
            if spec.id in passed
            else Status.INCONCLUSIVE
            if spec.id in inconclusive
            else Status.FAIL,
        )
        for spec in RULES
    ]
    card = compute_scores(results)
    assert (card.score, card.inconclusive_points, card.upper_bound, card.max_score) == (
        21,
        23,
        44,
        100,
    )
    assert [
        (item.category, item.score, item.inconclusive_points, item.upper_bound)
        for item in card.categories
    ] == [
        ("documentation", 4, 4, 8),
        ("structure", 2, 3, 5),
        ("testing", 6, 4, 10),
        ("ci_cd", 2, 2, 4),
        ("security", 4, 8, 12),
        ("maintainability", 3, 2, 5),
    ]
    assert [(item.passed, item.failed, item.inconclusive) for item in card.categories] == [
        (1, 5, 1),
        (1, 4, 1),
        (1, 3, 1),
        (1, 3, 1),
        (1, 3, 1),
        (1, 4, 1),
    ]
    assert compute_scores(tuple(results)) == card


@pytest.mark.trace("T-SCO-002")
@pytest.mark.parametrize(
    "defect", ["missing", "duplicate", "unknown", "order", "metadata", "points"]
)
def test_scoring_rejects_invalid_results(defect: str) -> None:
    results = [_result(spec, Status.PASS) for spec in RULES]
    if defect == "missing":
        results.pop()
    elif defect == "duplicate":
        results[-1] = results[0]
    elif defect == "unknown":
        results[-1] = _result(replace(results[-1].spec, id="MNT-999"), Status.PASS)
    elif defect == "order":
        results.reverse()
    elif defect == "metadata":
        results[0] = _result(replace(results[0].spec, weight=5), Status.PASS)
    else:
        # Simulate a corrupt result; normal construction also rejects incorrect points.
        object.__setattr__(results[0], "points", 1)
    with pytest.raises(ScoringError, match=r"catalog order|invalid points"):
        compute_scores(results)


@pytest.mark.trace("T-SCO-003")
@pytest.mark.parametrize("category", range(6))
def test_all_status_combinations_in_each_category(category: int) -> None:
    weights = WEIGHTS[category]
    first = sum(len(group) for group in WEIGHTS[:category])
    last = first + len(weights)
    choices = [{status: _result(spec, status) for status in _STATUSES} for spec in RULES]
    undetermined = tuple(options[Status.INCONCLUSIVE] for options in choices)
    for states in product(_STATUSES, repeat=len(weights)):
        middle = tuple(choices[i][state] for i, state in enumerate(states, start=first))
        card = compute_scores((*undetermined[:first], *middle, *undetermined[last:]))
        pairs = tuple(zip(weights, states, strict=True))
        lower = sum(weight for weight, state in pairs if state is Status.PASS)
        upper = sum(weight for weight, state in pairs if state is not Status.FAIL)
        item = card.categories[category]
        assert (item.score, item.upper_bound, item.max_points) == (lower, upper, MAXIMA[category])
        assert (card.score, card.upper_bound) == (lower, 100 - MAXIMA[category] + upper)
        assert (item.passed, item.failed, item.inconclusive) == tuple(
            states.count(s) for s in _STATUSES
        )
        assert 0 <= item.score <= item.upper_bound <= item.max_points
        assert 0 <= card.score <= card.upper_bound <= 100
        assert all(
            type(value) is int
            for value in (
                item.score,
                item.upper_bound,
                item.inconclusive_points,
                card.score,
                card.upper_bound,
                card.inconclusive_points,
            )
        )


@pytest.mark.trace("T-SCO-003")
@pytest.mark.parametrize(
    ("state", "bounds"),
    [(Status.PASS, (100, 100)), (Status.FAIL, (0, 0)), (Status.INCONCLUSIVE, (0, 100))],
)
def test_whole_catalog_extrema(state: Status, bounds: tuple[int, int]) -> None:
    card = compute_scores(tuple(_result(spec, state) for spec in RULES))
    assert (card.score, card.upper_bound) == bounds
