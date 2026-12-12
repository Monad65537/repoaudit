"""Consistency between SPECIFICATION.md and the implementation (T-CAT-006, T-DOC-002).

The specification is the normative source. These tests parse its tables and definitions and
compare them with the code, so that neither can change without the other.
"""

import dataclasses
import re

import pytest

from helpers.doc_tables import first_table, marked_table, read_document, section, unquote
from repoaudit.errors import ErrorCode, ExitCode
from repoaudit.limits import DEFAULT_LIMITS
from repoaudit.models import ALLOWED_BASES, Archetype, SkipReason, Status
from repoaudit.rules.catalog import CATEGORIES, RULES

SPEC = read_document("SPECIFICATION.md")


def _normalize_space(text: str) -> str:
    return " ".join(text.split())


@pytest.mark.trace("T-CAT-006")
def test_rule_table_matches_the_catalog() -> None:
    rows = marked_table(SPEC, "rule-table")
    expected = [
        [
            rule.id,
            rule.category.value,
            rule.title,
            str(rule.weight),
            rule.archetype.value,
            rule.confidence.value,
            rule.severity.value,
            rule.prerequisite or "-",
        ]
        for rule in RULES
    ]
    assert rows == expected


@pytest.mark.trace("T-CAT-006")
def test_detailed_rule_headings_match_the_catalog() -> None:
    definitions = section(SPEC, "### 7.4 ")
    headings = re.findall(
        r"^\*\*([A-Z]{2,3}-[0-9]{3}) - (.+?)\*\* \((.+?)\)$", definitions, re.M | re.S
    )
    assert [heading[0] for heading in headings] == [rule.id for rule in RULES]
    for (rule_id, title, raw_attributes), rule in zip(headings, RULES, strict=True):
        attributes = _normalize_space(raw_attributes)
        assert _normalize_space(title) == rule.title, rule_id
        expected = f"{rule.weight}, {rule.archetype}, {rule.confidence}"
        if rule.prerequisite is not None:
            expected += f"; prerequisite {rule.prerequisite}"
        assert attributes == expected, rule_id


@pytest.mark.trace("T-DOC-002")
def test_recommendations_match_the_specification() -> None:
    definitions = section(SPEC, "### 7.4 ")
    blocks = re.split(r"^(?=\*\*[A-Z]{2,3}-[0-9]{3} - )", definitions, flags=re.M)[1:]
    assert len(blocks) == len(RULES)
    for block, rule in zip(blocks, RULES, strict=True):
        assert block.startswith(f"**{rule.id} - ")
        match = re.search(r"^- Recommendation: \"(.+?)\"$", block, re.M | re.S)
        assert match is not None, rule.id
        assert _normalize_space(match.group(1)) == rule.recommendation, rule.id


@pytest.mark.trace("T-DOC-002")
def test_category_table_matches_the_catalog() -> None:
    rows = first_table(SPEC, "### 7.1 ")
    body, total = rows[:-1], rows[-1]
    expected = [
        [
            str(category.order),
            category.id.value,
            category.title,
            str(category.max_points),
            str(sum(rule.category is category.id for rule in RULES)),
        ]
        for category in CATEGORIES
    ]
    assert [[unquote(cell) for cell in row] for row in body] == expected
    assert total[3:] == ["**100**", "**34**"]


@pytest.mark.trace("T-DOC-002")
def test_limits_table_matches_the_defaults() -> None:
    rows = first_table(SPEC, "### 5.7 ")
    documented = {}
    for row in rows:
        number = re.match(r"[0-9,]+", row[1])
        assert number is not None, row
        documented[unquote(row[0])] = int(number.group(0).replace(",", ""))
    assert documented == dataclasses.asdict(DEFAULT_LIMITS)


@pytest.mark.trace("T-DOC-002")
def test_skip_reason_table_matches_the_model() -> None:
    rows = first_table(SPEC, "### 5.10 ")
    assert [unquote(row[0]) for row in rows] == [reason.value for reason in SkipReason]
    for row, reason in zip(rows, SkipReason, strict=True):
        effect = row[1]
        assert effect in {"gap", "none (policy)"}, row
        assert (effect == "gap") is reason.is_gap, reason


@pytest.mark.trace("T-DOC-002")
def test_error_code_table_matches_the_code() -> None:
    rows = first_table(SPEC, "### 8.4 ")
    assert [unquote(row[0]) for row in rows] == [code.value for code in ErrorCode]


@pytest.mark.trace("T-DOC-002")
def test_exit_code_table_matches_the_code() -> None:
    rows = first_table(SPEC, "### 8.2 ")
    assert [int(row[0]) for row in rows] == [int(code) for code in ExitCode]


@pytest.mark.trace("T-DOC-002", "T-MOD-002")
def test_status_basis_table_matches_the_model() -> None:
    rows = first_table(SPEC, "### 6.2 ")
    documented = {}
    for row in rows:
        archetype = Archetype(row[0])
        statuses = (Status.PASS, Status.FAIL, Status.INCONCLUSIVE)
        for status, cell in zip(statuses, row[1:], strict=True):
            documented[(archetype, status)] = {unquote(item.strip()) for item in cell.split(",")}
    implemented = {key: {basis.value for basis in value} for key, value in ALLOWED_BASES.items()}
    assert documented == implemented
