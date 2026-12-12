"""The rule catalog: category and rule metadata (SPECIFICATION.md Section 7).

The catalog is validated when this module is imported. Rule evaluation is not defined here.
"""

from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Final

from repoaudit.constants import MAX_SCORE
from repoaudit.models import (
    Archetype,
    CategoryId,
    CategorySpec,
    Confidence,
    RuleSpec,
    Severity,
)


class CatalogError(ValueError):
    """The rule catalog violates a structural invariant."""


CATEGORIES: Final[tuple[CategorySpec, ...]] = (
    CategorySpec(CategoryId.DOCUMENTATION, "Documentation", 20, 1, "DOC"),
    CategorySpec(CategoryId.STRUCTURE, "Repository structure", 15, 2, "STR"),
    CategorySpec(CategoryId.TESTING, "Testing", 20, 3, "TST"),
    CategorySpec(CategoryId.CI_CD, "CI/CD", 15, 4, "CI"),
    CategorySpec(CategoryId.SECURITY, "Security hygiene", 20, 5, "SEC"),
    CategorySpec(CategoryId.MAINTAINABILITY, "Maintainability", 10, 6, "MNT"),
)

_DOC: Final = CategoryId.DOCUMENTATION
_STR: Final = CategoryId.STRUCTURE
_TST: Final = CategoryId.TESTING
_CI: Final = CategoryId.CI_CD
_SEC: Final = CategoryId.SECURITY
_MNT: Final = CategoryId.MAINTAINABILITY

_PRESENCE: Final = Archetype.PRESENCE
_ABSENCE: Final = Archetype.ABSENCE
_MEASUREMENT: Final = Archetype.MEASUREMENT

_DETERMINISTIC: Final = Confidence.DETERMINISTIC
_HEURISTIC: Final = Confidence.HEURISTIC

RULES: Final[tuple[RuleSpec, ...]] = (
    # Documentation (20 points)
    RuleSpec(
        id="DOC-001",
        category=_DOC,
        title="README file present at root",
        weight=4,
        archetype=_PRESENCE,
        confidence=_DETERMINISTIC,
        severity=Severity.MEDIUM,
        description="Checks that the repository root contains a README file.",
        evidence=(
            "A regular file at the root named README or README.<ext>, with ext one of md, "
            "markdown, rst, txt, adoc, asciidoc or org (case-insensitive)."
        ),
        recommendation=(
            "Add a README file at the repository root that explains what the project does, "
            "how to install it and how to use it."
        ),
    ),
    RuleSpec(
        id="DOC-002",
        category=_DOC,
        title="README has substantive content",
        weight=2,
        archetype=_PRESENCE,
        confidence=_HEURISTIC,
        severity=Severity.LOW,
        description="Checks that the primary README contains substantive text.",
        evidence=(
            "The primary README decodes as UTF-8 or BOM-marked UTF-16 text and contains at "
            "least 300 non-whitespace characters."
        ),
        recommendation=(
            "Expand the README with a project description, installation steps, usage examples "
            "and links to further documentation."
        ),
        prerequisite="DOC-001",
    ),
    RuleSpec(
        id="DOC-003",
        category=_DOC,
        title="README documents installation",
        weight=3,
        archetype=_PRESENCE,
        confidence=_HEURISTIC,
        severity=Severity.LOW,
        description="Checks that the primary README has an installation section.",
        evidence=(
            "A heading of the primary README outside fenced code blocks matches install, "
            "installation, installing, setup, set up or getting started (case-insensitive)."
        ),
        recommendation=(
            "Add an 'Installation' section to the README describing supported platforms, "
            "prerequisites and installation commands."
        ),
        prerequisite="DOC-001",
    ),
    RuleSpec(
        id="DOC-004",
        category=_DOC,
        title="README documents usage",
        weight=3,
        archetype=_PRESENCE,
        confidence=_HEURISTIC,
        severity=Severity.LOW,
        description="Checks that the primary README has a usage section.",
        evidence=(
            "A heading of the primary README outside fenced code blocks matches usage, example, "
            "examples, quick start, quickstart, tutorial or how to use (case-insensitive)."
        ),
        recommendation="Add a 'Usage' section to the README with at least one runnable example.",
        prerequisite="DOC-001",
    ),
    RuleSpec(
        id="DOC-005",
        category=_DOC,
        title="License file present with content",
        weight=4,
        archetype=_PRESENCE,
        confidence=_DETERMINISTIC,
        severity=Severity.MEDIUM,
        description="Checks that the repository root contains a license file with license text.",
        evidence=(
            "A regular root file named LICENSE, LICENCE, COPYING or UNLICENSE (optionally with "
            "extension md, txt or rst), or LICENSE-* or LICENCE-*, that decodes as text with at "
            "least 100 non-whitespace characters."
        ),
        recommendation="Add a LICENSE file containing the full text of the project's license.",
    ),
    RuleSpec(
        id="DOC-006",
        category=_DOC,
        title="Changelog present",
        weight=2,
        archetype=_PRESENCE,
        confidence=_DETERMINISTIC,
        severity=Severity.LOW,
        description="Checks that a changelog is present.",
        evidence=(
            "A non-empty regular file in the root or docs/ whose stem is changelog, changes, "
            "history, news, releases, release-notes or release_notes, with a documentation "
            "extension or none."
        ),
        recommendation="Add a CHANGELOG file that records notable changes for each release.",
    ),
    RuleSpec(
        id="DOC-007",
        category=_DOC,
        title="Contribution guide present",
        weight=2,
        archetype=_PRESENCE,
        confidence=_DETERMINISTIC,
        severity=Severity.LOW,
        description="Checks that a contribution guide is present.",
        evidence=(
            "A non-empty regular file named CONTRIBUTING, with a documentation extension or "
            "none, in the root, docs/ or .github/."
        ),
        recommendation=(
            "Add a CONTRIBUTING file describing how to set up a development environment, run "
            "tests and submit changes."
        ),
    ),
    # Repository structure (15 points)
    RuleSpec(
        id="STR-001",
        category=_STR,
        title="Git ignore file defines patterns",
        weight=3,
        archetype=_PRESENCE,
        confidence=_DETERMINISTIC,
        severity=Severity.MEDIUM,
        description="Checks that the repository root has a .gitignore file with a pattern.",
        evidence=(
            "The root .gitignore decodes as text and contains a line that is neither blank nor "
            "a comment."
        ),
        recommendation=(
            "Add a .gitignore file that excludes build outputs, caches, virtual environments "
            "and local configuration."
        ),
    ),
    RuleSpec(
        id="STR-002",
        category=_STR,
        title="Project manifest present at root",
        weight=4,
        archetype=_PRESENCE,
        confidence=_DETERMINISTIC,
        severity=Severity.MEDIUM,
        description="Checks that the repository root contains a recognized project manifest.",
        evidence=(
            "A regular root file matching the manifest list of SPECIFICATION.md Appendix A.4, "
            "such as pyproject.toml, package.json, Cargo.toml or go.mod."
        ),
        recommendation=(
            "Add a standard project manifest (for example pyproject.toml, package.json, "
            "Cargo.toml or go.mod) that declares metadata and dependencies."
        ),
    ),
    RuleSpec(
        id="STR-003",
        category=_STR,
        title="Git attributes file defines rules",
        weight=2,
        archetype=_PRESENCE,
        confidence=_DETERMINISTIC,
        severity=Severity.LOW,
        description="Checks that the repository root has a .gitattributes file with a rule.",
        evidence=(
            "The root .gitattributes decodes as text and contains a line that is neither blank "
            "nor a comment."
        ),
        recommendation=(
            "Add a .gitattributes file that normalizes line endings (for example "
            "'* text=auto eol=lf') and marks binary files."
        ),
    ),
    RuleSpec(
        id="STR-004",
        category=_STR,
        title="No files larger than 10 MiB",
        weight=2,
        archetype=_ABSENCE,
        confidence=_DETERMINISTIC,
        severity=Severity.LOW,
        description="Checks that no file is larger than 10 MiB.",
        evidence=(
            "Sizes of all non-excluded regular files from lstat in a complete traversal; every "
            "file is at most 10,485,760 bytes."
        ),
        recommendation=(
            "Remove large files from the repository or store them with a dedicated large-file "
            "mechanism such as Git LFS or release assets."
        ),
    ),
    RuleSpec(
        id="STR-005",
        category=_STR,
        title="File names are portable across platforms",
        weight=2,
        archetype=_ABSENCE,
        confidence=_DETERMINISTIC,
        severity=Severity.LOW,
        description=(
            "Checks that every file and directory name is valid and distinct on Windows, macOS "
            "and Linux."
        ),
        evidence=(
            "In a complete traversal, no non-excluded entry name contains a reserved or control "
            "character, uses a reserved device name, ends with a space or period, or collides "
            "case-insensitively with a sibling."
        ),
        recommendation="Rename files so they are valid and distinct on Windows, macOS and Linux.",
    ),
    RuleSpec(
        id="STR-006",
        category=_STR,
        title="Root directory is not cluttered",
        weight=2,
        archetype=_MEASUREMENT,
        confidence=_DETERMINISTIC,
        severity=Severity.LOW,
        description=(
            "Checks that the repository root does not contain an excessive number of files."
        ),
        evidence=(
            "The fully listed root contains between 1 and 30 regular files whose names do not "
            "start with a period."
        ),
        recommendation=(
            "Move auxiliary files from the repository root into dedicated directories such as "
            "docs/, scripts/ or config/."
        ),
    ),
    # Testing (20 points)
    RuleSpec(
        id="TST-001",
        category=_TST,
        title="Test files present",
        weight=6,
        archetype=_PRESENCE,
        confidence=_HEURISTIC,
        severity=Severity.MEDIUM,
        description="Checks that the repository contains automated test files.",
        evidence=(
            "At least one source file located in a test directory or named according to a "
            "recognized test naming convention (SPECIFICATION.md Appendix A.6)."
        ),
        recommendation=(
            "Add automated tests in a dedicated tests/ directory using the standard test "
            "framework for the project's language."
        ),
    ),
    RuleSpec(
        id="TST-002",
        category=_TST,
        title="Test-to-source file ratio of at least 10 percent",
        weight=4,
        archetype=_MEASUREMENT,
        confidence=_HEURISTIC,
        severity=Severity.LOW,
        description=(
            "Checks that the number of test files is at least 10 percent of the number of "
            "non-test source files."
        ),
        evidence=(
            "With T test files and S non-test source files counted in a complete traversal: "
            "T >= 1 and 10 * T >= S."
        ),
        recommendation=(
            "Increase test coverage of the code base by adding test modules for untested "
            "source modules."
        ),
    ),
    RuleSpec(
        id="TST-003",
        category=_TST,
        title="Test runner configuration present",
        weight=4,
        archetype=_PRESENCE,
        confidence=_HEURISTIC,
        severity=Severity.LOW,
        description="Checks that a test runner is configured.",
        evidence=(
            "A test configuration file (Appendix A.7), a pytest section in pyproject.toml or "
            "setup.cfg, tox.ini, a non-default package.json test script, or a manifest of a "
            "language with a built-in test runner."
        ),
        recommendation=(
            "Configure the test runner explicitly (for example [tool.pytest.ini_options] in "
            "pyproject.toml) so tests run consistently for every contributor."
        ),
    ),
    RuleSpec(
        id="TST-004",
        category=_TST,
        title="CI runs automated tests",
        weight=4,
        archetype=_PRESENCE,
        confidence=_HEURISTIC,
        severity=Severity.MEDIUM,
        description="Checks that CI configuration runs automated tests.",
        evidence=(
            "A non-comment line of a CI file matches a recognized test command (Appendix B.1)."
        ),
        recommendation=(
            "Add a CI step that runs the full automated test suite on every push and pull request."
        ),
        prerequisite="CI-001",
    ),
    RuleSpec(
        id="TST-005",
        category=_TST,
        title="Test coverage measurement configured",
        weight=2,
        archetype=_PRESENCE,
        confidence=_HEURISTIC,
        severity=Severity.LOW,
        description="Checks that test coverage measurement is configured.",
        evidence=(
            "A coverage configuration file (Appendix A.8), coverage settings in pyproject.toml, "
            "setup.cfg, tox.ini or package.json, or a coverage marker (Appendix B.2) in a CI or "
            "tool configuration file."
        ),
        recommendation=(
            "Measure test coverage (for example with coverage.py or the coverage option of "
            "your test runner) and report it in CI."
        ),
    ),
    # CI/CD (15 points)
    RuleSpec(
        id="CI-001",
        category=_CI,
        title="CI configuration present",
        weight=5,
        archetype=_PRESENCE,
        confidence=_DETERMINISTIC,
        severity=Severity.MEDIUM,
        description="Checks that continuous integration configuration is present.",
        evidence="A non-empty regular CI file at a recognized location (Appendix A.9).",
        recommendation=(
            "Add a continuous integration workflow that runs on every push and pull request."
        ),
    ),
    RuleSpec(
        id="CI-002",
        category=_CI,
        title="CI runs static analysis",
        weight=3,
        archetype=_PRESENCE,
        confidence=_HEURISTIC,
        severity=Severity.LOW,
        description="Checks that CI runs static analysis.",
        evidence=(
            "A non-comment line of a CI file matches a recognized linter, formatter check or "
            "type checker command (Appendix B.3)."
        ),
        recommendation="Run a linter, formatter check or type checker in CI.",
        prerequisite="CI-001",
    ),
    RuleSpec(
        id="CI-003",
        category=_CI,
        title="CI action references pinned to commit SHAs",
        weight=3,
        archetype=_ABSENCE,
        confidence=_HEURISTIC,
        severity=Severity.MEDIUM,
        description="Checks that CI action references are pinned to full commit SHAs.",
        evidence=(
            "All CI files were read and every uses: reference is local, a Docker image pinned "
            "by sha256 digest, or owner/repo[/path]@<40 lowercase hexadecimal characters>."
        ),
        recommendation=(
            "Pin every third-party action to a full 40-character commit SHA and record the "
            "version in a trailing comment; let dependency-update automation propose updates."
        ),
        prerequisite="CI-001",
    ),
    RuleSpec(
        id="CI-004",
        category=_CI,
        title="CI does not pipe remote scripts into a shell",
        weight=2,
        archetype=_ABSENCE,
        confidence=_HEURISTIC,
        severity=Severity.MEDIUM,
        description=(
            "Checks that CI does not pipe downloaded scripts directly into a shell or interpreter."
        ),
        evidence=(
            "All CI files were read and no non-comment line matches a pipe-to-shell pattern "
            "(Appendix B.4)."
        ),
        recommendation=(
            "Download scripts to a file, verify a checksum or signature, then execute them; "
            "prefer pinned, versioned installers or actions."
        ),
        prerequisite="CI-001",
    ),
    RuleSpec(
        id="CI-005",
        category=_CI,
        title="Build or release automation present",
        weight=2,
        archetype=_PRESENCE,
        confidence=_HEURISTIC,
        severity=Severity.LOW,
        description="Checks that CI builds or publishes distributable artifacts.",
        evidence=(
            "A non-comment line of a CI file matches a build or release command (Appendix B.5), "
            "or a release configuration file (Appendix A.10) exists."
        ),
        recommendation=(
            "Automate building distributable artifacts (and, where applicable, publishing "
            "releases) in CI."
        ),
        prerequisite="CI-001",
    ),
    # Security hygiene (20 points)
    RuleSpec(
        id="SEC-001",
        category=_SEC,
        title="Security policy present",
        weight=4,
        archetype=_PRESENCE,
        confidence=_DETERMINISTIC,
        severity=Severity.MEDIUM,
        description="Checks that a security policy is present.",
        evidence=(
            "A non-empty regular file named SECURITY, with a documentation extension or none, "
            "in the root, docs/ or .github/."
        ),
        recommendation=(
            "Add a SECURITY.md describing supported versions and how to report vulnerabilities "
            "privately."
        ),
    ),
    RuleSpec(
        id="SEC-002",
        category=_SEC,
        title="No potential secrets detected",
        weight=8,
        archetype=_ABSENCE,
        confidence=_HEURISTIC,
        severity=Severity.HIGH,
        description=(
            "Checks scanned text files for a documented, limited set of potential secret patterns."
        ),
        evidence=(
            "Every in-scope text file was fully read and none matches a secret pattern of "
            "SPECIFICATION.md Section 10. Matched values are never recorded."
        ),
        recommendation=(
            "Remove the potential secret from the repository, rotate the credential, and purge "
            "it from version-control history if it was ever committed."
        ),
    ),
    RuleSpec(
        id="SEC-003",
        category=_SEC,
        title="No sensitive files present",
        weight=4,
        archetype=_ABSENCE,
        confidence=_HEURISTIC,
        severity=Severity.HIGH,
        description=(
            "Checks that no files with names typical of private keys, credential stores or "
            "environment files are present."
        ),
        evidence=(
            "In a complete traversal, no non-excluded file or link name matches the "
            "sensitive-name list (Appendix A.11)."
        ),
        recommendation=(
            "Remove private keys, credential stores and environment files from the repository, "
            "rotate any exposed credentials, and add the patterns to .gitignore."
        ),
    ),
    RuleSpec(
        id="SEC-004",
        category=_SEC,
        title="Git ignore file excludes environment files",
        weight=2,
        archetype=_PRESENCE,
        confidence=_DETERMINISTIC,
        severity=Severity.LOW,
        description="Checks that the root .gitignore excludes environment files.",
        evidence=(
            "A trimmed line of the root .gitignore equals one of .env, /.env, .env*, /.env*, "
            ".env.*, /.env.*, *.env, *.env*, **/.env or **/.env*."
        ),
        recommendation=(
            "Add '.env' (and related patterns such as '.env.*') to .gitignore so local "
            "environment files are never committed; keep a committed '.env.example' instead."
        ),
        prerequisite="STR-001",
    ),
    RuleSpec(
        id="SEC-005",
        category=_SEC,
        title="Dependency update automation configured",
        weight=2,
        archetype=_PRESENCE,
        confidence=_DETERMINISTIC,
        severity=Severity.LOW,
        description="Checks that automated dependency updates are configured.",
        evidence=(
            "A non-empty Dependabot or Renovate configuration file at a recognized location "
            "(Appendix A.12)."
        ),
        recommendation=(
            "Enable automated dependency updates (for example Dependabot or Renovate) so "
            "vulnerable dependencies are upgraded promptly."
        ),
    ),
    # Maintainability (10 points)
    RuleSpec(
        id="MNT-001",
        category=_MNT,
        title="Linter or formatter configured",
        weight=3,
        archetype=_PRESENCE,
        confidence=_DETERMINISTIC,
        severity=Severity.LOW,
        description="Checks that a linter or formatter is configured.",
        evidence=(
            "A linter or formatter configuration file (Appendix A.13), a corresponding tool "
            "table in pyproject.toml, a corresponding section in setup.cfg or tox.ini, or an "
            "eslintConfig or prettier key in package.json."
        ),
        recommendation=(
            "Configure a linter and formatter (for example Ruff, ESLint with Prettier, "
            "golangci-lint or rustfmt) and commit the configuration."
        ),
    ),
    RuleSpec(
        id="MNT-002",
        category=_MNT,
        title="EditorConfig present",
        weight=1,
        archetype=_PRESENCE,
        confidence=_DETERMINISTIC,
        severity=Severity.INFO,
        description="Checks that an EditorConfig file is present.",
        evidence="A non-empty regular .editorconfig file at the root.",
        recommendation=(
            "Add an .editorconfig file to keep indentation, encoding and line endings "
            "consistent across editors."
        ),
    ),
    RuleSpec(
        id="MNT-003",
        category=_MNT,
        title="Pre-commit hook framework configured",
        weight=1,
        archetype=_PRESENCE,
        confidence=_DETERMINISTIC,
        severity=Severity.INFO,
        description="Checks that a pre-commit hook framework is configured.",
        evidence=(
            "A pre-commit or Lefthook configuration file at the root, or a root .husky "
            "directory containing a regular file. Hooks are never executed."
        ),
        recommendation=(
            "Configure pre-commit hooks (for example with pre-commit) that run formatting and "
            "lint checks before each commit."
        ),
    ),
    RuleSpec(
        id="MNT-004",
        category=_MNT,
        title="Dependency lockfile present",
        weight=2,
        archetype=_PRESENCE,
        confidence=_HEURISTIC,
        severity=Severity.LOW,
        description="Checks that a dependency lockfile or fully pinned requirements file exists.",
        evidence=(
            "A non-empty root lockfile (Appendix A.14), or a root requirements*.txt file whose "
            "every requirement line pins a version with == or ===."
        ),
        recommendation=(
            "Commit a lockfile (or fully pinned requirements) so builds resolve the same "
            "dependency versions."
        ),
    ),
    RuleSpec(
        id="MNT-005",
        category=_MNT,
        title="No source file exceeds 1,000 lines",
        weight=2,
        archetype=_ABSENCE,
        confidence=_DETERMINISTIC,
        severity=Severity.LOW,
        description="Checks that no source file exceeds 1,000 lines.",
        evidence=(
            "In a complete traversal, every source file (Appendix A.5) was read and has at most "
            "1,000 lines."
        ),
        recommendation="Split very long source files into smaller, cohesive modules.",
    ),
    RuleSpec(
        id="MNT-006",
        category=_MNT,
        title="Static type checking configured",
        weight=1,
        archetype=_PRESENCE,
        confidence=_HEURISTIC,
        severity=Severity.INFO,
        description="Checks that static type checking is configured.",
        evidence=(
            "A type checker configuration file (Appendix A.15), a type checker table in "
            "pyproject.toml, a mypy section in setup.cfg, or a manifest of a statically typed "
            "language."
        ),
        recommendation=(
            "Enable a static type checker (for example mypy or Pyright for Python, or "
            "TypeScript's strict mode) and run it in CI."
        ),
    ),
)


def _find_cycle(rules: Sequence[RuleSpec]) -> list[str] | None:
    """Return one prerequisite cycle as a list of rule IDs, or ``None`` if there is none."""
    prerequisite_of = {rule.id: rule.prerequisite for rule in rules}
    for start in sorted(prerequisite_of):
        path = [start]
        current = prerequisite_of[start]
        while current is not None and current in prerequisite_of:
            if current in path:
                return [*path[path.index(current) :], current]
            path.append(current)
            current = prerequisite_of[current]
    return None


def validate_catalog(
    categories: Sequence[CategorySpec], rules: Sequence[RuleSpec], *, max_score: int = MAX_SCORE
) -> None:
    """Raise :class:`CatalogError` if the catalog violates an invariant of Section 7."""
    category_ids = [category.id for category in categories]
    if sorted(category_ids) != sorted(CategoryId) or len(set(category_ids)) != len(CategoryId):
        raise CatalogError("every category must be defined exactly once")
    if [category.order for category in categories] != list(range(1, len(categories) + 1)):
        raise CatalogError("categories must be listed in order 1..n")
    prefixes = [category.rule_prefix for category in categories]
    if len(set(prefixes)) != len(prefixes):
        raise CatalogError("category rule prefixes must be unique")
    if sum(category.max_points for category in categories) != max_score:
        raise CatalogError(f"category maxima must sum to {max_score}")

    by_category = {category.id: category for category in categories}
    rule_ids = [rule.id for rule in rules]
    duplicates = sorted({rule_id for rule_id in rule_ids if rule_ids.count(rule_id) > 1})
    if duplicates:
        raise CatalogError(f"duplicate rule IDs: {', '.join(duplicates)}")
    for rule in rules:
        category = by_category.get(rule.category)
        if category is None:
            raise CatalogError(f"{rule.id} references an unknown category")
        if not rule.id.startswith(f"{category.rule_prefix}-"):
            raise CatalogError(f"{rule.id} does not use the prefix of category {category.id}")
        if rule.prerequisite is not None and rule.prerequisite not in rule_ids:
            raise CatalogError(f"{rule.id} references unknown prerequisite {rule.prerequisite}")

    expected_order = sorted(rules, key=lambda rule: (by_category[rule.category].order, rule.id))
    if list(rules) != expected_order:
        raise CatalogError("rules must be ordered by category order, then by rule ID")

    for category in categories:
        weights = [rule.weight for rule in rules if rule.category is category.id]
        if not weights:
            raise CatalogError(f"category {category.id} has no rules")
        if sum(weights) != category.max_points:
            raise CatalogError(
                f"rule weights of {category.id} sum to {sum(weights)}, "
                f"expected {category.max_points}"
            )

    cycle = _find_cycle(rules)
    if cycle is not None:
        raise CatalogError(f"prerequisite cycle: {' -> '.join(cycle)}")


validate_catalog(CATEGORIES, RULES)

CATEGORIES_BY_ID: Final[Mapping[CategoryId, CategorySpec]] = MappingProxyType(
    {category.id: category for category in CATEGORIES}
)
RULES_BY_ID: Final[Mapping[str, RuleSpec]] = MappingProxyType({rule.id: rule for rule in RULES})


def rules_in_category(category: CategoryId) -> tuple[RuleSpec, ...]:
    """Return the rules of ``category`` in catalog order."""
    if category not in CATEGORIES_BY_ID:
        raise KeyError(category)
    return tuple(rule for rule in RULES if rule.category is category)
