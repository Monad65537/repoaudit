"""Render ``docs/RULES.md`` from the rule catalog (T-DOC-003).

Regenerate after an approved catalog change with ``uv run python tests/helpers/rules_doc.py``;
``tests/quality/test_rules_doc.py`` fails while the file and the catalog differ.
"""

from pathlib import Path

from repoaudit.constants import MAX_SCORE
from repoaudit.rules.catalog import CATEGORIES, rules_in_category

DOCUMENT = Path(__file__).resolve().parents[2] / "docs" / "RULES.md"
_MARKDOWN_SPECIAL = "\\`*_[]<>|"


def _text(value: str) -> str:
    """Escape the catalog text so that Markdown shows it literally."""
    return "".join(f"\\{ch}" if ch in _MARKDOWN_SPECIAL else ch for ch in value)


def render() -> str:
    lines = [
        "# RepoAudit Rule Catalog",
        "",
        "<!-- Generated from src/repoaudit/rules/catalog.py by tests/helpers/rules_doc.py;",
        "     do not edit by hand. SPECIFICATION.md Section 7 is normative. -->",
        "",
        f"RepoAudit 0.1.0 evaluates {sum(len(rules_in_category(c.id)) for c in CATEGORIES)}"
        f" rules worth {MAX_SCORE} points in six categories. A rule earns its weight only when"
        " it passes; an inconclusive rule adds its weight to the upper bound only. Rule IDs"
        " are permanent. See SPECIFICATION.md Section 6 for the statuses and Section 7 for the"
        " exact pass conditions, recognized names and patterns.",
        "",
        "| Category | Rules | Maximum points |",
        "|---|---|---|",
    ]
    lines += [
        f"| {c.title} | {c.rule_prefix}-001..{c.rule_prefix}-"
        f"{len(rules_in_category(c.id)):03} | {c.max_points} |"
        for c in CATEGORIES
    ]
    lines += [f"| **Total** | | **{MAX_SCORE}** |", ""]
    for category in CATEGORIES:
        lines += [f"## {category.title} ({category.max_points} points)", ""]
        for rule in rules_in_category(category.id):
            prerequisite = f"; prerequisite {rule.prerequisite}" if rule.prerequisite else ""
            lines += [
                f"### {rule.id} - {_text(rule.title)}",
                "",
                f"Weight {rule.weight}; {rule.archetype.value}; {rule.confidence.value};"
                f" failure severity {rule.severity.value}{prerequisite}.",
                "",
                f"- Checks: {_text(rule.description)}",
                f"- Evidence: {_text(rule.evidence)}",
                f"- Recommendation: {_text(rule.recommendation)}",
                "",
            ]
    return "\n".join(lines).rstrip("\n") + "\n"


if __name__ == "__main__":
    DOCUMENT.write_bytes(render().encode("utf-8"))
