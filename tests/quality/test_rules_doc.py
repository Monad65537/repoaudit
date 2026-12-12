"""``docs/RULES.md`` matches the rule catalog (T-DOC-003)."""

import pytest

from helpers.rules_doc import DOCUMENT, render

pytestmark = pytest.mark.trace("T-DOC-003")


def test_rules_document_is_generated_from_the_catalog() -> None:
    assert DOCUMENT.read_bytes().decode("utf-8") == render()


def test_rules_document_lists_every_rule_once() -> None:
    from repoaudit.rules.catalog import RULES

    text = render()
    assert [line.split(" ")[1] for line in text.splitlines() if line.startswith("### ")] == [
        rule.id for rule in RULES
    ]
    assert sum(rule.weight for rule in RULES) == 100
