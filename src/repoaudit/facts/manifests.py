"""Structured configuration facts (SPECIFICATION.md Section 5.8).

Parsers run on text already decoded by the analyzer; nothing here reads files. Only the
facts the rules need are kept (table names, section names, a few keys); parsed values and
parser messages are discarded, because they can quote repository content.

``tomllib`` and ``json`` raise ``ValueError`` subclasses for syntax errors, and plain
``ValueError`` for values they cannot represent (for example integers longer than the
interpreter's digit limit); nesting beyond the interpreter's recursion limit raises
``RecursionError``. ``configparser`` raises ``configparser.Error``. These are the expected
failures of untrusted input and are recorded as ``malformed_file``; any other exception
is a defect and propagates.
"""

import configparser
import json
import tomllib
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from repoaudit.models import Diagnostic, DiagnosticCode, Issue
from repoaudit.paths import RelPath

LINTER_TABLES: Final = ("ruff", "black", "isort", "pylint", "flake8", "autopep8", "yapf")
LINTER_SECTIONS: Final = ("flake8", "pylint", "isort", "pycodestyle")
TYPE_CHECKER_TABLES: Final = ("mypy", "pyright", "basedpyright", "ty")
_TOOL_TABLES: Final = ("coverage", "pytest", *LINTER_TABLES, *TYPE_CHECKER_TABLES)
_INI_SECTIONS: Final = ("tool:pytest", "mypy", *LINTER_SECTIONS)
_JSON_KEYS: Final = ("nyc", "c8", "eslintConfig", "prettier")


class ParseFormat(StrEnum):
    TOML = "TOML"
    JSON = "JSON"
    INI = "INI"


@dataclass(frozen=True, slots=True)
class ConfigFacts:
    """Facts of one parsed root configuration file, or the reason it could not be used."""

    path: RelPath
    format: ParseFormat
    issue: Issue | None = None
    tables: tuple[str, ...] = ()
    """Recognized TOML tables, INI sections or JSON keys."""
    diagnostic_line: int | None = None
    coverage_section: bool = False
    test_script: bool = False
    """package.json: a string ``scripts.test`` without "no test specified"."""
    jest_coverage: bool = False
    """package.json: a ``jest`` object with ``collectCoverage`` or ``coverageThreshold``."""

    @property
    def parsed(self) -> bool:
        return self.issue is None

    @property
    def diagnostic(self) -> Diagnostic | None:
        if self.issue is Issue.MALFORMED_FILE:
            return Diagnostic(
                DiagnosticCode.MALFORMED_FILE, self.path, self.format.value, self.diagnostic_line
            )
        return None

    def has_table(self, name: str) -> bool:
        return name in self.tables


def unavailable(
    path: RelPath, parse_format: ParseFormat, issue: Issue, *, line: int | None = None
) -> ConfigFacts:
    return ConfigFacts(path, parse_format, issue=issue, diagnostic_line=line)


def parse_toml(path: RelPath, text: str) -> ConfigFacts:
    try:
        data = tomllib.loads(text)
    except (ValueError, RecursionError) as error:
        return unavailable(
            path, ParseFormat.TOML, Issue.MALFORMED_FILE, line=getattr(error, "lineno", None)
        )
    tool = data.get("tool")
    tables = []
    if isinstance(tool, dict):
        tables.extend(f"tool.{key}" for key in _TOOL_TABLES if isinstance(tool.get(key), dict))
        pytest = tool.get("pytest")
        if isinstance(pytest, dict) and isinstance(pytest.get("ini_options"), dict):
            tables.append("tool.pytest.ini_options")
    return ConfigFacts(path, ParseFormat.TOML, tables=tuple(tables))


def parse_ini(path: RelPath, text: str) -> ConfigFacts:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read_string(text)
    except configparser.Error as error:
        line = getattr(error, "lineno", None)
        if line is None and isinstance(error, configparser.ParsingError):
            line = min((number for number, _ in error.errors), default=None)
        return unavailable(path, ParseFormat.INI, Issue.MALFORMED_FILE, line=line)
    return ConfigFacts(
        path,
        ParseFormat.INI,
        tables=tuple(section for section in _INI_SECTIONS if parser.has_section(section)),
        coverage_section=any(section.startswith("coverage:") for section in parser.sections()),
    )


def _reject_json_constant(_: str) -> None:
    raise ValueError("non-standard JSON numeric constant")


def parse_package_json(path: RelPath, text: str) -> ConfigFacts:
    try:
        data = json.loads(text, parse_constant=_reject_json_constant)
    except (ValueError, RecursionError) as error:
        return unavailable(
            path, ParseFormat.JSON, Issue.MALFORMED_FILE, line=getattr(error, "lineno", None)
        )
    if not isinstance(data, dict):  # a manifest must be a JSON object
        return unavailable(path, ParseFormat.JSON, Issue.MALFORMED_FILE)
    scripts = data.get("scripts")
    test = scripts.get("test") if isinstance(scripts, dict) else None
    jest = data.get("jest")
    return ConfigFacts(
        path,
        ParseFormat.JSON,
        tables=tuple(key for key in _JSON_KEYS if key in data),
        test_script=isinstance(test, str) and "no test specified" not in test,
        jest_coverage=isinstance(jest, dict)
        and ("collectCoverage" in jest or "coverageThreshold" in jest),
    )
