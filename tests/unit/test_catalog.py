"""Tests for the rule catalog (T-CAT-001 to T-CAT-005, T-CAT-007, T-CAT-008).

Expected values are literal restatements of SPECIFICATION.md Section 7, never derived from
the catalog under test.
"""

import dataclasses
import re
from collections import Counter

import pytest

from repoaudit.models import Archetype, CategoryId, CategorySpec, Confidence, RuleSpec, Severity
from repoaudit.rules import catalog
from repoaudit.rules.catalog import (
    CATEGORIES,
    CATEGORIES_BY_ID,
    RULES,
    RULES_BY_ID,
    CatalogError,
    rules_in_category,
    validate_catalog,
)

# Rule ID, category, weight, prerequisite (SPECIFICATION.md Section 7.2), in catalog order.
EXPECTED_RULES = [
    ("DOC-001", "documentation", 4, None),
    ("DOC-002", "documentation", 2, "DOC-001"),
    ("DOC-003", "documentation", 3, "DOC-001"),
    ("DOC-004", "documentation", 3, "DOC-001"),
    ("DOC-005", "documentation", 4, None),
    ("DOC-006", "documentation", 2, None),
    ("DOC-007", "documentation", 2, None),
    ("STR-001", "structure", 3, None),
    ("STR-002", "structure", 4, None),
    ("STR-003", "structure", 2, None),
    ("STR-004", "structure", 2, None),
    ("STR-005", "structure", 2, None),
    ("STR-006", "structure", 2, None),
    ("TST-001", "testing", 6, None),
    ("TST-002", "testing", 4, None),
    ("TST-003", "testing", 4, None),
    ("TST-004", "testing", 4, "CI-001"),
    ("TST-005", "testing", 2, None),
    ("CI-001", "ci_cd", 5, None),
    ("CI-002", "ci_cd", 3, "CI-001"),
    ("CI-003", "ci_cd", 3, "CI-001"),
    ("CI-004", "ci_cd", 2, "CI-001"),
    ("CI-005", "ci_cd", 2, "CI-001"),
    ("SEC-001", "security", 4, None),
    ("SEC-002", "security", 8, None),
    ("SEC-003", "security", 4, None),
    ("SEC-004", "security", 2, "STR-001"),
    ("SEC-005", "security", 2, None),
    ("MNT-001", "maintainability", 3, None),
    ("MNT-002", "maintainability", 1, None),
    ("MNT-003", "maintainability", 1, None),
    ("MNT-004", "maintainability", 2, None),
    ("MNT-005", "maintainability", 2, None),
    ("MNT-006", "maintainability", 1, None),
]

EXPECTED_CATEGORY_MAXIMA = {
    "documentation": 20,
    "structure": 15,
    "testing": 20,
    "ci_cd": 15,
    "security": 20,
    "maintainability": 10,
}

ID_PATTERN = re.compile(r"(DOC|STR|TST|CI|SEC|MNT)-[0-9]{3}")
PREFIX_OF_CATEGORY = {
    "documentation": "DOC",
    "structure": "STR",
    "testing": "TST",
    "ci_cd": "CI",
    "security": "SEC",
    "maintainability": "MNT",
}


@pytest.mark.trace("T-CAT-001")
def test_rule_ids_are_unique_well_formed_and_match_their_category() -> None:
    ids = [rule.id for rule in RULES]
    assert len(ids) == 34
    assert len(set(ids)) == 34
    for rule in RULES:
        match = ID_PATTERN.fullmatch(rule.id)
        assert match is not None, rule.id
        assert match.group(1) == PREFIX_OF_CATEGORY[rule.category.value], rule.id


@pytest.mark.trace("T-CAT-002")
def test_category_sums_and_total() -> None:
    sums = Counter()
    for rule in RULES:
        sums[rule.category.value] += rule.weight
    assert dict(sums) == EXPECTED_CATEGORY_MAXIMA
    assert sum(rule.weight for rule in RULES) == 100
    assert {category.id.value: category.max_points for category in CATEGORIES} == (
        EXPECTED_CATEGORY_MAXIMA
    )
    assert sum(category.max_points for category in CATEGORIES) == 100


@pytest.mark.trace("T-CAT-003")
def test_weights_are_positive_integers_and_categories_are_defined() -> None:
    defined = {category.id for category in CATEGORIES}
    for rule in RULES:
        assert type(rule.weight) is int
        assert rule.weight > 0
        assert rule.category in defined


@pytest.mark.trace("T-CAT-004")
def test_literal_snapshot_of_the_catalog() -> None:
    actual = [(rule.id, rule.category.value, rule.weight, rule.prerequisite) for rule in RULES]
    assert actual == EXPECTED_RULES


@pytest.mark.trace("T-CAT-005")
def test_prerequisites_exist_and_are_acyclic() -> None:
    by_id = {rule.id: rule for rule in RULES}
    for rule in RULES:
        seen = {rule.id}
        current = rule.prerequisite
        while current is not None:
            assert current in by_id, f"{rule.id} references unknown {current}"
            assert current not in seen, f"cycle through {rule.id}"
            seen.add(current)
            current = by_id[current].prerequisite
    prerequisites = {rule.prerequisite for rule in RULES} - {None}
    assert prerequisites == {"DOC-001", "CI-001", "STR-001"}
    for prerequisite in prerequisites:
        assert by_id[prerequisite].prerequisite is None


@pytest.mark.trace("T-CAT-007")
def test_every_rule_has_complete_metadata() -> None:
    for rule in RULES:
        assert isinstance(rule, RuleSpec)
        for text in (rule.title, rule.description, rule.evidence, rule.recommendation):
            assert text.strip()
            assert text.isascii()
        assert isinstance(rule.severity, Severity)
        assert isinstance(rule.confidence, Confidence)
        assert isinstance(rule.archetype, Archetype)


@pytest.mark.trace("T-CAT-007")
def test_archetype_counts_match_the_specification() -> None:
    counts = Counter(rule.archetype.value for rule in RULES)
    assert counts == {"presence": 25, "absence": 7, "measurement": 2}
    measurement = sorted(rule.id for rule in RULES if rule.archetype is Archetype.MEASUREMENT)
    assert measurement == ["STR-006", "TST-002"]


@pytest.mark.trace("T-CAT-008")
def test_catalog_order_and_lookup_tables() -> None:
    assert [category.id.value for category in CATEGORIES] == list(EXPECTED_CATEGORY_MAXIMA)
    assert [category.order for category in CATEGORIES] == [1, 2, 3, 4, 5, 6]
    assert [rule.id for rule in RULES] == [row[0] for row in EXPECTED_RULES]
    assert list(RULES_BY_ID) == [row[0] for row in EXPECTED_RULES]
    assert list(CATEGORIES_BY_ID) == list(CategoryId)
    assert [rule.id for rule in rules_in_category(CategoryId.CI_CD)] == [
        "CI-001",
        "CI-002",
        "CI-003",
        "CI-004",
        "CI-005",
    ]
    with pytest.raises(TypeError):
        RULES_BY_ID["DOC-001"] = RULES[0]  # type: ignore[index]
    assert isinstance(catalog.RULES, tuple)
    assert isinstance(catalog.CATEGORIES, tuple)


# --- Validator rejection cases (T-CAT-008) ------------------------------------------------


def _replace_rule(rules: list[RuleSpec], rule_id: str, **changes: object) -> list[RuleSpec]:
    return [dataclasses.replace(rule, **changes) if rule.id == rule_id else rule for rule in rules]


@pytest.mark.trace("T-CAT-008")
def test_validator_accepts_the_shipped_catalog() -> None:
    validate_catalog(CATEGORIES, RULES)


@pytest.mark.trace("T-CAT-008")
def test_validator_rejects_duplicate_rule_ids() -> None:
    rules = [*RULES[:7], RULES[6], *RULES[7:]]
    with pytest.raises(CatalogError, match="duplicate"):
        validate_catalog(CATEGORIES, rules)


@pytest.mark.trace("T-CAT-008")
def test_validator_rejects_a_missing_or_duplicated_category() -> None:
    with pytest.raises(CatalogError, match="category"):
        validate_catalog(CATEGORIES[:-1], RULES)
    with pytest.raises(CatalogError, match="category"):
        validate_catalog((*CATEGORIES, CATEGORIES[0]), RULES)


@pytest.mark.trace("T-CAT-008")
def test_validator_rejects_wrong_category_orders_and_prefixes() -> None:
    reordered = (CATEGORIES[1], CATEGORIES[0], *CATEGORIES[2:])
    with pytest.raises(CatalogError, match="order"):
        validate_catalog(reordered, RULES)
    duplicate_prefix = (
        *CATEGORIES[:-1],
        CategorySpec(CategoryId.MAINTAINABILITY, "Maintainability", 10, 6, "SEC"),
    )
    with pytest.raises(CatalogError, match="prefix"):
        validate_catalog(duplicate_prefix, RULES)


@pytest.mark.trace("T-CAT-008")
def test_validator_rejects_wrong_sums() -> None:
    rules = _replace_rule(list(RULES), "DOC-001", weight=5)
    with pytest.raises(CatalogError, match="sum"):
        validate_catalog(CATEGORIES, rules)
    shifted = _replace_rule(_replace_rule(list(RULES), "DOC-001", weight=5), "MNT-001", weight=2)
    with pytest.raises(CatalogError, match="documentation"):
        validate_catalog(CATEGORIES, shifted)
    raised_maximum = (
        dataclasses.replace(CATEGORIES[0], max_points=21),
        *CATEGORIES[1:],
    )
    with pytest.raises(CatalogError, match="100"):
        validate_catalog(raised_maximum, RULES)


@pytest.mark.trace("T-CAT-008")
def test_validator_rejects_an_empty_category() -> None:
    rules = [rule for rule in RULES if rule.category is not CategoryId.MAINTAINABILITY]
    categories = (
        *CATEGORIES[:4],
        dataclasses.replace(CATEGORIES[4], max_points=29),
        dataclasses.replace(CATEGORIES[5], max_points=1),
    )
    rules = _replace_rule(rules, "SEC-002", weight=17)
    with pytest.raises(CatalogError, match="no rules"):
        validate_catalog(categories, rules)


@pytest.mark.trace("T-CAT-008")
def test_validator_rejects_a_prefix_that_does_not_match_the_category() -> None:
    rules = _replace_rule(list(RULES), "DOC-007", category=CategoryId.STRUCTURE)
    with pytest.raises(CatalogError, match="prefix"):
        validate_catalog(CATEGORIES, rules)


@pytest.mark.trace("T-CAT-008")
def test_validator_rejects_unknown_prerequisites() -> None:
    rules = _replace_rule(list(RULES), "DOC-002", prerequisite="DOC-099")
    with pytest.raises(CatalogError, match="unknown prerequisite"):
        validate_catalog(CATEGORIES, rules)


@pytest.mark.trace("T-CAT-008")
def test_validator_rejects_prerequisite_cycles() -> None:
    two_cycle = _replace_rule(list(RULES), "DOC-001", prerequisite="DOC-002")
    with pytest.raises(CatalogError, match="cycle: DOC-001 -> DOC-002 -> DOC-001"):
        validate_catalog(CATEGORIES, two_cycle)
    three_cycle = _replace_rule(
        _replace_rule(_replace_rule(list(RULES), "DOC-002", prerequisite="DOC-003"),
                      "DOC-003", prerequisite="DOC-004"),
        "DOC-004", prerequisite="DOC-002",
    )  # fmt: skip
    with pytest.raises(CatalogError, match="cycle: DOC-002 -> DOC-003 -> DOC-004 -> DOC-002"):
        validate_catalog(CATEGORIES, three_cycle)


@pytest.mark.trace("T-CAT-008")
def test_validator_rejects_misordered_rules() -> None:
    rules = list(RULES)
    rules[0], rules[1] = rules[1], rules[0]
    with pytest.raises(CatalogError, match="ordered"):
        validate_catalog(CATEGORIES, rules)
    by_category_reversed = sorted(RULES, key=lambda rule: (-len(rule.category), rule.id))
    if by_category_reversed != list(RULES):
        with pytest.raises(CatalogError, match="ordered"):
            validate_catalog(CATEGORIES, by_category_reversed)
