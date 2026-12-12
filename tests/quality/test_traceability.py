"""Integrity of the requirements traceability matrix and the test catalog (T-DOC-001)."""

import ast
import re
from collections import Counter
from pathlib import Path

import pytest

from helpers.doc_tables import REPO_ROOT, marked_table, read_document
from repoaudit.rules.catalog import RULES

pytestmark = pytest.mark.trace("T-DOC-001")

PLAN = read_document("docs/IMPLEMENTATION_PLAN.md")
TRACE = read_document("docs/REQUIREMENTS_TRACEABILITY.md")
TEST_CATALOG = marked_table(PLAN, "test-catalog")
CATALOG_IDS = [row[0] for row in TEST_CATALOG]
REQUIREMENTS = marked_table(TRACE, "req-table")
RULE_TRACE = marked_table(TRACE, "rule-trace")

FIXTURES = ["AF-EMPTY", "AF-MINIMAL", "AF-COMPLETE", "AF-MIXED", "AF-INCOMPLETE"]
# Manually calculated totals (docs/REQUIREMENTS_TRACEABILITY.md): (score, inconclusive points).
EXPECTED_FIXTURE_TOTALS = {
    "AF-EMPTY": (0, 0),
    "AF-MINIMAL": (22, 0),
    "AF-COMPLETE": (100, 0),
    "AF-MIXED": (45, 0),
    "AF-INCOMPLETE": (90, 10),
}


def _test_ids(cell: str) -> list[str]:
    return [item.strip() for item in cell.split(",") if item.strip()]


def test_catalog_ids_are_unique_and_well_formed() -> None:
    assert len(CATALOG_IDS) == len(set(CATALOG_IDS))
    for row in TEST_CATALOG:
        assert re.fullmatch(r"T-[A-Z]{2,3}(?:-[A-Z]{2,3})?-[0-9]{3}", row[0]), row[0]
        assert row[3].isdigit(), row
        assert 1 <= int(row[3]) <= 6, row


def test_every_requirement_has_existing_tests() -> None:
    requirement_ids = [row[0] for row in REQUIREMENTS]
    assert len(requirement_ids) == len(set(requirement_ids))
    known = set(CATALOG_IDS)
    for row in REQUIREMENTS:
        tests = _test_ids(row[5])
        assert tests, f"{row[0]} has no tests"
        unknown = [test for test in tests if test not in known]
        assert not unknown, f"{row[0]} references unknown tests {unknown}"


def test_every_catalog_test_is_referenced() -> None:
    referenced = {test for row in REQUIREMENTS for test in _test_ids(row[5])}
    referenced |= {row[2] for row in RULE_TRACE}
    assert sorted(set(CATALOG_IDS) - referenced) == []


def test_rule_trace_matches_the_catalog() -> None:
    assert [(row[0], int(row[1])) for row in RULE_TRACE] == [
        (rule.id, rule.weight) for rule in RULES
    ]
    for row in RULE_TRACE:
        assert row[2] == f"T-RUL-{row[0]}"
        assert row[2] in CATALOG_IDS
        assert set(row[3:8]) <= {"P", "F", "I"}, row


def test_fixture_totals_match_the_manual_calculation() -> None:
    score: Counter[str] = Counter()
    inconclusive: Counter[str] = Counter()
    for row in RULE_TRACE:
        weight = int(row[1])
        for fixture, cell in zip(FIXTURES, row[3:8], strict=True):
            if cell == "P":
                score[fixture] += weight
            elif cell == "I":
                inconclusive[fixture] += weight
    actual = {fixture: (score[fixture], inconclusive[fixture]) for fixture in FIXTURES}
    assert actual == EXPECTED_FIXTURE_TOTALS


# --- Catalog tests implemented so far ---------------------------------------------------------


def _trace_markers(module: Path) -> set[str]:
    """Return the test IDs named in ``pytest.mark.trace(...)`` anywhere in ``module``."""
    tree = ast.parse(module.read_text(encoding="utf-8"), filename=str(module))
    found: set[str] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "trace"
        ):
            found.update(
                argument.value
                for argument in node.args
                if isinstance(argument, ast.Constant) and isinstance(argument.value, str)
            )
    return found


def _implemented_phases() -> int:
    match = re.search(r"Phase ([0-9]) implemented", PLAN)
    assert match is not None, "the plan status line must name the last implemented phase"
    return int(match.group(1))


def test_catalog_tests_of_implemented_phases_exist_in_their_modules() -> None:
    tests_root = REPO_ROOT / "tests"
    last_phase = _implemented_phases()
    missing = []
    for test_id, module, _, phase in TEST_CATALOG:
        if int(phase) > last_phase or not module.endswith(".py"):
            continue
        path = tests_root / module
        if not path.is_file() or test_id not in _trace_markers(path):
            missing.append(f"{test_id} in {module}")
    assert missing == []


def test_trace_markers_name_catalog_tests() -> None:
    known = set(CATALOG_IDS)
    unknown = []
    for module in sorted((REPO_ROOT / "tests").rglob("test_*.py")):
        unknown += [f"{test_id} in {module.name}" for test_id in _trace_markers(module) - known]
    assert unknown == []
