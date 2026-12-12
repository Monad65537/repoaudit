"""Standards-compliant JSON Schema validation with the reference validator (T-RPT-011).

``jsonschema`` is a development-only dependency (SPECIFICATION.md Section 9.1); ``src/``
never imports it. These tests are real: they validate the checked-in schema against the
draft 2020-12 meta-schema bundled with ``jsonschema`` and validate real reports from the
golden files and from the public CLI. Network access is refused for the duration of every
test, so the meta-schema must resolve offline. The incomplete fixture simulates one denied
read, as in the golden-report tests.

The dependency-free validator in ``helpers.schema_check`` is retained and run on the same
inputs: it refuses unknown schema keywords, so a schema change that it does not
understand fails loudly instead of being ignored. Properties that JSON Schema cannot
express (sums, cross-field arithmetic, ordering) remain covered by the independent
semantic assertions of ``test_golden.py`` and ``test_contents.py``.
"""

import copy
import json
import socket
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError as MetaSchemaError

from helpers.audit_helpers import prepare_audit
from helpers.doc_tables import REPO_ROOT
from helpers.fixture_repositories import complete_tree, mixed_tree
from helpers.repo_builder import build
from helpers.schema_check import SCHEMA, SchemaError, validate_report
from repoaudit.cli import main

pytestmark = pytest.mark.trace("T-RPT-011")

GOLDEN = REPO_ROOT / "tests" / "reporting" / "golden"
GOLDEN_NAMES = ("empty", "minimal", "complete", "mixed", "incomplete")
TREES = {
    "empty": {},
    "minimal": {"README.md": "# Demo\n"},
    "complete": complete_tree(),
    "mixed": mixed_tree(),
    "incomplete": complete_tree(incomplete=True),
}


@pytest.fixture(autouse=True)
def offline(monkeypatch: pytest.MonkeyPatch) -> None:
    """Refuse any socket use: schema resolution must not touch the network."""

    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("network access attempted during schema validation")

    for name in ("socket", "create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, refuse)


def validator() -> Draft202012Validator:
    return Draft202012Validator(SCHEMA)


def golden(name: str) -> dict:
    return json.loads((GOLDEN / f"{name}.json").read_text(encoding="utf-8"))


def keywords(report: object) -> set[str]:
    """Every failing keyword, including those inside ``allOf``/``if`` subschemas."""

    def walk(errors: Iterator) -> Iterator[str]:
        for error in errors:
            yield error.validator
            yield from walk(iter(error.context))

    return set(walk(validator().iter_errors(report)))


def test_schema_conforms_to_the_draft_2020_12_meta_schema() -> None:
    assert SCHEMA["$schema"] == Draft202012Validator.META_SCHEMA["$id"]
    Draft202012Validator.check_schema(SCHEMA)


def test_meta_schema_check_is_active() -> None:
    broken = copy.deepcopy(SCHEMA)
    broken["properties"]["summary"] = {"type": "no-such-type"}
    with pytest.raises(MetaSchemaError):
        Draft202012Validator.check_schema(broken)


@pytest.mark.parametrize("name", GOLDEN_NAMES)
def test_golden_json_reports_are_valid(name: str) -> None:
    report = golden(name)
    validator().validate(report)
    validate_report(report)  # the dependency-free validator agrees


@pytest.mark.parametrize("name", GOLDEN_NAMES)
@pytest.mark.parametrize("threshold", [None, "50"])
def test_public_cli_reports_are_valid(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsysbinary: pytest.CaptureFixture[bytes],
    name: str,
    threshold: str | None,
) -> None:
    root = build(tmp_path / "repo", TREES[name])
    arguments = ["scan", str(root), "--format", "json"]
    if threshold is not None:
        arguments += ["--fail-under", threshold]
    with monkeypatch.context() as faults:
        if name == "incomplete":
            prepare_audit(root, faults, unread=["src/demo/extra.py"])
        code = main(arguments)
    raw, _ = capsysbinary.readouterr()
    report = json.loads(raw.decode("utf-8"))
    assert code in (0, 1)
    validator().validate(report)
    validate_report(report)


def _set(*path: object, value: object) -> Callable[[dict], None]:
    def mutate(report: dict) -> None:
        target = report
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value

    return mutate


def _delete(*path: object) -> Callable[[dict], None]:
    def mutate(report: dict) -> None:
        target = report
        for key in path[:-1]:
            target = target[key]
        del target[path[-1]]

    return mutate


def _incomplete_with_duplicate_reasons(report: dict) -> None:
    report["scan"]["complete"] = False
    report["summary"]["scan_complete"] = False
    report["scan"]["incomplete_reasons"] = ["io_error", "io_error"]


def _passing_rule_marked_failed(report: dict) -> None:
    rule = next(item for item in report["rules"] if item["points"] > 0)
    rule["status"] = "fail"
    rule["basis"] = "violation_found"


VIOLATIONS = [
    ("required", _delete("summary", "score")),
    ("required", _delete("rules", 0, "evidence")),
    ("additionalProperties", _set("summary", "extra", value=1)),
    ("additionalProperties", _set("scan", "statistics", "extra", value=1)),
    ("type", _set("summary", "scan_complete", value="yes")),
    ("type", _set("summary", "score", value=True)),
    ("type", _set("rules", 0, "evidence", value=[1])),
    ("enum", _set("rules", 0, "status", value="unknown")),
    ("enum", _set("target", "vcs", value="svn")),
    ("const", _set("summary", "max_score", value=101)),
    ("const", _set("summary", "rules_total", value=33)),
    ("minimum", _set("summary", "score", value=-1)),
    ("maximum", _set("summary", "score", value=101)),
    ("maximum", _set("summary", "threshold", value=100.5)),
    ("minimum", _set("scan", "statistics", "files_read", value=-1)),
    ("pattern", _set("rules", 0, "id", value="bad")),
    ("minLength", _set("rules", 0, "summary", value="")),
    ("minItems", lambda report: report["categories"].pop()),
    ("maxItems", lambda report: report["rules"].append(copy.deepcopy(report["rules"][0]))),
    ("uniqueItems", _incomplete_with_duplicate_reasons),
    ("const", _passing_rule_marked_failed),  # if/then/else: a failed rule earns 0 points
]


@pytest.mark.parametrize(
    ("keyword", "mutate"),
    VIOLATIONS,
    ids=[f"{index:02d}-{keyword}" for index, (keyword, _) in enumerate(VIOLATIONS)],
)
def test_deliberate_violations_are_rejected_by_both_validators(
    keyword: str, mutate: Callable[[dict], None]
) -> None:
    report = golden("complete")
    assert keywords(report) == set()
    mutate(report)
    assert keyword in keywords(report)
    with pytest.raises(SchemaError):
        validate_report(report)


def test_semantic_consistency_is_outside_json_schema() -> None:
    """A schema-valid report can still be arithmetically inconsistent; this is why the
    golden and content tests keep independent semantic assertions."""
    report = golden("mixed")
    first = report["categories"][0]
    first["score"] = first["max_points"] - first["score"]
    assert keywords(report) == set()
    categories_total = sum(item["score"] for item in report["categories"])
    assert categories_total != report["summary"]["score"]
