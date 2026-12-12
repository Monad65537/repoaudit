"""Score computation (SPECIFICATION.md Section 6.4).

``score`` (the lower bound) is the sum of the weights of passed rules: a conservative
score, not a confidence estimate. ``upper_bound`` adds the weights of inconclusive rules: an
arithmetic bound on what the score could be if every undecided rule passed. Completeness
of the scan and certainty of a heuristic rule are separate matters (Section 1.3).
"""

from collections.abc import Sequence
from dataclasses import dataclass

from repoaudit.constants import MAX_SCORE
from repoaudit.models import CategoryId, RuleResult, Status
from repoaudit.rules.catalog import CATEGORIES, RULES


class ScoringError(ValueError):
    """The results violate a scoring invariant (a defect)."""


@dataclass(frozen=True, slots=True)
class CategoryScore:
    category: CategoryId
    max_points: int
    score: int
    inconclusive_points: int
    passed: int
    failed: int
    inconclusive: int

    @property
    def upper_bound(self) -> int:
        return self.score + self.inconclusive_points


@dataclass(frozen=True, slots=True)
class ScoreCard:
    categories: tuple[CategoryScore, ...]
    score: int
    inconclusive_points: int
    max_score: int

    @property
    def upper_bound(self) -> int:
        return self.score + self.inconclusive_points


def compute_scores(results: Sequence[RuleResult]) -> ScoreCard:
    """Aggregate exactly one result per catalog rule, in catalog order."""
    if any(not isinstance(result, RuleResult) for result in results):
        raise ScoringError("every result must be a RuleResult")
    if tuple(result.spec for result in results) != RULES:
        raise ScoringError("results must contain exactly one result per rule in catalog order")
    for result in results:
        expected = result.spec.weight if result.status is Status.PASS else 0
        if type(result.points) is not int or result.points != expected:
            raise ScoringError(f"invalid points for {result.spec.id}")
    categories = []
    for category in CATEGORIES:
        members = [result for result in results if result.spec.category is category.id]
        score = sum(result.points for result in members)
        undecided = sum(
            result.spec.weight for result in members if result.status is Status.INCONCLUSIVE
        )
        if sum(result.spec.weight for result in members) != category.max_points:
            raise ScoringError(f"weights of {category.id} do not sum to its maximum")
        if not 0 <= score <= score + undecided <= category.max_points:
            raise ScoringError(f"score bounds of {category.id} are out of range")
        categories.append(
            CategoryScore(
                category=category.id,
                max_points=category.max_points,
                score=score,
                inconclusive_points=undecided,
                passed=sum(1 for r in members if r.status is Status.PASS),
                failed=sum(1 for r in members if r.status is Status.FAIL),
                inconclusive=sum(1 for r in members if r.status is Status.INCONCLUSIVE),
            )
        )
    card = ScoreCard(
        categories=tuple(categories),
        score=sum(item.score for item in categories),
        inconclusive_points=sum(item.inconclusive_points for item in categories),
        max_score=sum(item.max_points for item in categories),
    )
    _check_invariants(card, results)
    return card


def _check_invariants(card: ScoreCard, results: Sequence[RuleResult]) -> None:
    if card.max_score != MAX_SCORE:
        raise ScoringError("category maxima do not sum to 100")
    if not 0 <= card.score <= card.upper_bound <= card.max_score:
        raise ScoringError("I1: score bounds out of range")
    if (card.score == MAX_SCORE) != all(r.status is Status.PASS for r in results):
        raise ScoringError("I2: score 100 must mean every rule passed")
    if (card.upper_bound == MAX_SCORE) != all(r.status is not Status.FAIL for r in results):
        raise ScoringError("I3: upper bound 100 must mean no rule failed")
