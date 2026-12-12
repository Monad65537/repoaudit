"""Structured configuration parsing (SPECIFICATION.md Section 5.8)."""

from collections.abc import Callable
from dataclasses import asdict

import pytest

from helpers.secrets_factory import aws_access_key_id, sentinel
from repoaudit.facts.manifests import (
    ConfigFacts,
    ParseFormat,
    parse_ini,
    parse_package_json,
    parse_toml,
)
from repoaudit.models import DiagnosticCode, Issue
from repoaudit.paths import RelPath

SECRET_TEXT = sentinel("manifest").decode()


def p(name: str) -> RelPath:
    return RelPath((name,))


def assert_no_leak(facts: ConfigFacts) -> None:
    rendered = repr(facts) + str(facts.diagnostic)
    assert SECRET_TEXT not in rendered
    assert "SENTINEL" not in "".join(facts.tables)


@pytest.mark.trace("T-RD-008")
@pytest.mark.parametrize(
    ("parser", "name", "text", "parse_format"),
    [
        (parse_toml, "pyproject.toml", f'[project\nname = "{SECRET_TEXT}"', ParseFormat.TOML),
        (parse_toml, "pyproject.toml", f'a = "{SECRET_TEXT}"\na = 2\n', ParseFormat.TOML),
        (parse_toml, "pyproject.toml", "x = " + "9" * 5000 + "\n", ParseFormat.TOML),
        (parse_toml, "pyproject.toml", "x = " + "[" * 100_000, ParseFormat.TOML),
        (parse_package_json, "package.json", f'{{"name": "{SECRET_TEXT}"', ParseFormat.JSON),
        (parse_package_json, "package.json", "[" * 100_000 + "]" * 100_000, ParseFormat.JSON),
        (parse_package_json, "package.json", "1" * 5000, ParseFormat.JSON),
        (parse_package_json, "package.json", f'["{SECRET_TEXT}"]', ParseFormat.JSON),
        (parse_package_json, "package.json", "null", ParseFormat.JSON),
        (parse_package_json, "package.json", '{"nyc":NaN}', ParseFormat.JSON),
        (parse_ini, "setup.cfg", f"no section header {SECRET_TEXT}\n", ParseFormat.INI),
        (parse_ini, "setup.cfg", "[a]\nx\n  = 1\n[a\n", ParseFormat.INI),
    ],
)
def test_malformed_input_yields_a_value_free_diagnostic(
    parser: Callable[[RelPath, str], ConfigFacts], name: str, text: str, parse_format: ParseFormat
) -> None:
    facts = parser(p(name), text)
    assert facts.issue is Issue.MALFORMED_FILE
    assert not facts.parsed
    assert facts.tables == ()
    diagnostic = facts.diagnostic
    assert diagnostic is not None
    assert (diagnostic.code, diagnostic.path, diagnostic.detail) == (
        DiagnosticCode.MALFORMED_FILE,
        p(name),
        parse_format.value,
    )
    assert_no_leak(facts)


def test_toml_facts_keep_recognized_nested_tables_only() -> None:
    text = (
        "[project]\nname = 'x'\n"
        "[tool.pytest.ini_options]\naddopts = '-q'\n"
        "[tool.coverage.run]\nbranch = true\n"
        "[tool.a.b.c.d]\nx = 1\n"
        "[[tool.list]]\nx = 1\n"
        'inline = {key = "value"}\n'
    )
    facts = parse_toml(p("pyproject.toml"), text)
    assert facts.parsed
    assert facts.diagnostic is None
    assert facts.tables == ("tool.coverage", "tool.pytest", "tool.pytest.ini_options")
    assert facts.has_table("tool.coverage")


def test_toml_comments_and_strings_are_not_tables() -> None:
    text = '# [tool.ruff]\nnote = "[tool.mypy]"\n'
    facts = parse_toml(p("pyproject.toml"), text)
    assert facts.parsed
    assert facts.tables == ()


def test_ini_sections_are_exact_and_case_sensitive() -> None:
    text = "[tool:pytest]\naddopts=-q\n[coverage:run]\nbranch=1\n; [flake8]\n[Mypy]\n"
    facts = parse_ini(p("setup.cfg"), text)
    assert facts.tables == ("tool:pytest",)
    assert facts.coverage_section
    assert not facts.has_table("mypy")


def test_ini_interpolation_and_duplicates_are_tolerated() -> None:
    facts = parse_ini(p("tox.ini"), "[tox]\na = %(missing)s\n[tox]\nb = 1\n")
    assert facts.parsed
    assert facts.tables == ()


@pytest.mark.parametrize(
    ("text", "test_script", "jest_coverage"),
    [
        ('{"scripts": {"test": "jest"}}', True, False),
        ('{"scripts": {"test": "echo \\"Error: no test specified\\" && exit 1"}}', False, False),
        ('{"scripts": {"test": 1}}', False, False),
        ('{"scripts": ["test"]}', False, False),
        ('{"jest": {"collectCoverage": true}}', False, True),
        ('{"jest": {"coverageThreshold": {}}}', False, True),
        ('{"jest": "collectCoverage"}', False, False),
        ('{"description": "scripts test collectCoverage"}', False, False),
    ],
)
def test_package_json_facts(text: str, test_script: bool, jest_coverage: bool) -> None:
    facts = parse_package_json(p("package.json"), text)
    assert facts.parsed
    assert (facts.test_script, facts.jest_coverage) == (test_script, jest_coverage)


def test_package_json_keeps_only_top_level_keys() -> None:
    facts = parse_package_json(p("package.json"), '{"nyc": {}, "a": {"prettier": 1}}')
    assert facts.tables == ("nyc",)
    assert facts.has_table("nyc")
    assert not facts.has_table("prettier")


def test_facts_are_immutable() -> None:
    facts = parse_toml(p("pyproject.toml"), "[project]\n")
    with pytest.raises(AttributeError):
        facts.tables = ()  # type: ignore[misc]


@pytest.mark.trace("T-RD-008")
def test_parser_diagnostics_keep_only_available_numeric_locations() -> None:
    json_facts = parse_package_json(p("package.json"), "{\n  broken: true\n}")
    ini_facts = parse_ini(p("setup.cfg"), "\n[section]\nno separator\n")
    for facts, expected_line in ((json_facts, 2), (ini_facts, 3)):
        assert facts.diagnostic is not None
        assert facts.diagnostic.line == expected_line
        assert "separator" not in repr(facts)
        assert "broken" not in repr(facts)


@pytest.mark.trace("T-RD-008")
def test_valid_manifest_facts_discard_arbitrary_keys_and_sections() -> None:
    key = aws_access_key_id()
    facts = (
        parse_toml(p("pyproject.toml"), f'[{key}]\n[tool."ruff.extra"]\n["tool.ruff"]\n'),
        parse_ini(p("setup.cfg"), f"[{key}]\n[coverage:{key}]\n"),
        parse_package_json(p("package.json"), f'{{"{key}": 1}}'),
    )
    assert facts[0].tables == ()
    assert facts[1].coverage_section
    for item in facts:
        assert item.parsed
        assert key not in repr(item)
        assert key not in repr(asdict(item))
