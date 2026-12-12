"""Recognized file names (SPECIFICATION.md Appendix A) as pure predicates.

All matching is case-insensitive: names are compared by their ``name_key`` (NFC, then
casefold), and ``*`` matches any sequence of characters within one name component.
"""

from collections.abc import Iterable
from fnmatch import fnmatchcase
from typing import Final

from repoaudit.paths import RelPath, name_key


def _keys(names: Iterable[str]) -> frozenset[str]:
    return frozenset(name_key(name) for name in names)


def _matches_any(name: str, patterns: Iterable[str]) -> bool:
    key = name_key(name)
    return any(fnmatchcase(key, pattern) for pattern in patterns)


def _patterns(*patterns: str) -> tuple[str, ...]:
    return tuple(name_key(pattern) for pattern in patterns)


# --- A.1 to A.3 Documentation ------------------------------------------------------------

DOC_EXTENSIONS: Final = ("md", "markdown", "rst", "txt", "adoc", "asciidoc", "org")
README_PREFERENCE: Final = ("md", "markdown", "rst", "adoc", "asciidoc", "org", "txt", "")


def has_doc_stem(name: str, stem: str) -> bool:
    """``stem`` or ``stem.<ext>`` with an A.1 documentation extension."""
    key = name_key(name)
    return key == stem or any(key == f"{stem}.{extension}" for extension in DOC_EXTENSIONS)


def is_readme(name: str) -> bool:
    return has_doc_stem(name, "readme")


def readme_rank(name: str) -> int:
    """Position of the README's extension in the preference order of DOC-001."""
    key = name_key(name)
    extension = key[len("readme.") :] if key.startswith("readme.") else ""
    return README_PREFERENCE.index(extension)


_LICENSE_STEMS: Final = ("license", "licence", "copying", "unlicense")


def is_license(name: str) -> bool:
    key = name_key(name)
    if key.startswith(("license-", "licence-")):
        return True
    return any(
        key == stem or key in (f"{stem}.md", f"{stem}.txt", f"{stem}.rst")
        for stem in _LICENSE_STEMS
    )


_CHANGELOG_STEMS: Final = (
    "changelog",
    "changes",
    "history",
    "news",
    "releases",
    "release-notes",
    "release_notes",
)


def is_changelog(name: str) -> bool:
    return any(has_doc_stem(name, stem) for stem in _CHANGELOG_STEMS)


def is_contributing(name: str) -> bool:
    return has_doc_stem(name, "contributing")


def is_security_policy(name: str) -> bool:
    return has_doc_stem(name, "security")


# --- A.4 Manifests and language markers ----------------------------------------------------

_MANIFESTS: Final = _patterns(
    "pyproject.toml",
    "setup.py",
    "setup.cfg",
    "package.json",
    "deno.json",
    "deno.jsonc",
    "Cargo.toml",
    "go.mod",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "settings.gradle",
    "settings.gradle.kts",
    "Gemfile",
    "*.gemspec",
    "composer.json",
    "mix.exs",
    "Package.swift",
    "pubspec.yaml",
    "CMakeLists.txt",
    "meson.build",
    "Makefile.PL",
    "DESCRIPTION",
    "Project.toml",
    "*.cabal",
    "stack.yaml",
    "dune-project",
    "*.csproj",
    "*.fsproj",
    "*.vbproj",
    "*.sln",
    "Directory.Build.props",
    "build.sbt",
    "rebar.config",
    "flake.nix",
)


def is_manifest(name: str) -> bool:
    return _matches_any(name, _MANIFESTS)


BUILTIN_TEST_RUNNER_MANIFESTS: Final = _keys(
    (
        "go.mod",
        "Cargo.toml",
        "mix.exs",
        "pom.xml",
        "build.gradle",
        "build.gradle.kts",
        "Package.swift",
        "deno.json",
        "deno.jsonc",
    )
)
"""Manifests whose ecosystem has a built-in test runner (TST-003)."""

_TYPED_MANIFESTS: Final = _patterns(
    "go.mod",
    "Cargo.toml",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "Package.swift",
    "*.csproj",
    "*.fsproj",
    "*.sln",
)


def is_typed_language_manifest(name: str) -> bool:
    """Manifest of a statically typed language (MNT-006)."""
    return _matches_any(name, _TYPED_MANIFESTS)


PYPROJECT: Final = name_key("pyproject.toml")
SETUP_CFG: Final = name_key("setup.cfg")
TOX_INI: Final = name_key("tox.ini")
PACKAGE_JSON: Final = name_key("package.json")
GITIGNORE: Final = name_key(".gitignore")
GITATTRIBUTES: Final = name_key(".gitattributes")
EDITORCONFIG: Final = name_key(".editorconfig")

# --- A.5 and A.6 Source and test files ----------------------------------------------------

SOURCE_EXTENSIONS: Final = frozenset(
    [
        "py",
        "pyi",
        "js",
        "jsx",
        "mjs",
        "cjs",
        "ts",
        "tsx",
        "mts",
        "cts",
        "vue",
        "svelte",
        "go",
        "rs",
        "java",
        "kt",
        "kts",
        "scala",
        "groovy",
        "rb",
        "php",
        "cs",
        "fs",
        "vb",
        "c",
        "h",
        "cc",
        "cpp",
        "cxx",
        "hpp",
        "hh",
        "hxx",
        "m",
        "mm",
        "swift",
        "dart",
        "lua",
        "pl",
        "pm",
        "r",
        "jl",
        "ex",
        "exs",
        "erl",
        "hrl",
        "hs",
        "ml",
        "mli",
        "clj",
        "cljs",
        "elm",
        "zig",
        "nim",
        "sh",
        "bash",
        "zsh",
        "ps1",
        "psm1",
    ]
)
_JS_EXTENSIONS: Final = ("js", "jsx", "mjs", "cjs", "ts", "tsx", "mts", "cts")
TEST_DIRECTORIES: Final = frozenset(
    ("test", "tests", "spec", "specs", "__tests__", "testing", "e2e")
)
_TEST_NAMES: Final = _patterns(
    "test_*.py",
    "*_test.py",
    "*_test.go",
    *(f"*.test.{extension}" for extension in _JS_EXTENSIONS),
    *(f"*.spec.{extension}" for extension in _JS_EXTENSIONS),
    "*Test.java",
    "*Tests.java",
    "*IT.java",
    "*Test.kt",
    "*Tests.kt",
    "*Test.cs",
    "*Tests.cs",
    "*_spec.rb",
    "*_test.rb",
    "test_*.rb",
    "*Test.php",
    "*_test.exs",
    "*Tests.swift",
    "*_test.dart",
)


def is_source_name(name: str) -> bool:
    """A.5: a source extension, excluding minified JavaScript and CSS."""
    key = name_key(name)
    if key.endswith((".min.js", ".min.css")):
        return False
    stem, dot, extension = key.rpartition(".")
    return bool(dot) and bool(stem) and extension in SOURCE_EXTENSIONS


def is_source(path: RelPath) -> bool:
    return not path.is_root and is_source_name(path.name)


def is_test(path: RelPath) -> bool:
    """A.6: a source file inside a test directory or with a test file name."""
    if not is_source(path):
        return False
    if any(name_key(part) in TEST_DIRECTORIES for part in path.parts[:-1]):
        return True
    return _matches_any(path.name, _TEST_NAMES)


# --- A.7 and A.8 Test and coverage configuration --------------------------------------------

_TEST_CONFIG: Final = _patterns(
    "pytest.ini",
    "tox.ini",
    "noxfile.py",
    "conftest.py",
    "jest.config.*",
    "vitest.config.*",
    "vitest.workspace.*",
    "karma.conf.*",
    ".mocharc*",
    "ava.config.*",
    "playwright.config.*",
    "cypress.config.*",
    "phpunit.xml",
    "phpunit.xml.dist",
    ".rspec",
    "CTestTestfile.cmake",
)
CONFTEST: Final = name_key("conftest.py")


def is_test_config(name: str) -> bool:
    """A.7 test runner configuration file (root; ``conftest.py`` also in ``tests/``)."""
    return _matches_any(name, _TEST_CONFIG)


_COVERAGE_ROOT: Final = _patterns(
    ".coveragerc",
    "codecov.yml",
    ".codecov.yml",
    ".nycrc",
    ".nycrc.json",
    ".nycrc.yml",
    ".nycrc.yaml",
    ".c8rc",
    ".c8rc.json",
    "tarpaulin.toml",
    ".tarpaulin.toml",
)
_COVERAGE_GITHUB: Final = _patterns("codecov.yml", ".codecov.yml")


def is_coverage_config(name: str, *, in_github: bool = False) -> bool:
    """A.8 coverage configuration file (root; Codecov files also in ``.github/``)."""
    return _matches_any(name, _COVERAGE_GITHUB if in_github else _COVERAGE_ROOT)


_COVERAGE_LINE_FILES: Final = _patterns(
    "pyproject.toml", "setup.cfg", "tox.ini", "package.json", "jest.config.*", "vitest.config.*"
)


def is_coverage_line_file(name: str) -> bool:
    """Root files whose non-comment lines are searched for coverage markers (TST-005)."""
    return _matches_any(name, _COVERAGE_LINE_FILES)


# --- A.9 and A.10 CI and release configuration ----------------------------------------------

_YAML: Final = _patterns("*.yml", "*.yaml")
CI_LOCATIONS: Final[tuple[tuple[tuple[str, ...], tuple[str, ...]], ...]] = (
    (
        (),
        _patterns(
            ".gitlab-ci.yml",
            "azure-pipelines.yml",
            "azure-pipelines.yaml",
            ".travis.yml",
            "Jenkinsfile",
            "bitbucket-pipelines.yml",
            ".drone.yml",
            ".woodpecker.yml",
            ".woodpecker.yaml",
            "appveyor.yml",
            ".appveyor.yml",
            ".cirrus.yml",
        ),
    ),
    ((".github", "workflows"), _YAML),
    ((".gitea", "workflows"), _YAML),
    ((".forgejo", "workflows"), _YAML),
    ((".azure-pipelines",), _YAML),
    ((".circleci",), _patterns("config.yml", "config.yaml")),
    ((".woodpecker",), _YAML),
    ((".buildkite",), _patterns("pipeline.yml", "pipeline.yaml")),
)
"""CI locations (directory names below the root) and the file-name patterns in each."""


def ci_patterns(location: tuple[str, ...]) -> tuple[str, ...]:
    for names, patterns in CI_LOCATIONS:
        if names == location:
            return patterns
    raise KeyError(location)


def matches_patterns(name: str, patterns: tuple[str, ...]) -> bool:
    return _matches_any(name, patterns)


_RELEASE_CONFIG: Final = _patterns(
    ".goreleaser.yml",
    ".goreleaser.yaml",
    ".releaserc",
    ".releaserc.json",
    ".releaserc.yml",
    ".releaserc.yaml",
    "release.config.js",
    "release-please-config.json",
    ".release-it.json",
)


def is_release_config(name: str) -> bool:
    return _matches_any(name, _RELEASE_CONFIG)


# --- A.11 Sensitive files --------------------------------------------------------------------

_SENSITIVE: Final = _patterns(
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "*.jks",
    "*.keystore",
    "*.kdbx",
    "*.ppk",
    "*.tfstate",
    "*.tfstate.backup",
    "id_rsa",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    ".netrc",
    "_netrc",
    ".pypirc",
    ".htpasswd",
    ".git-credentials",
)
_ENV_SAFE_SUFFIXES: Final = (".example", ".sample", ".template", ".dist", ".defaults", ".tpl")


def is_sensitive(name: str) -> bool:
    key = name_key(name)
    if key == ".env" or key.startswith(".env."):
        return not key.endswith(_ENV_SAFE_SUFFIXES)
    return _matches_any(name, _SENSITIVE)


# --- A.12 Dependency update automation -------------------------------------------------------

DEPENDENCY_UPDATE_LOCATIONS: Final[tuple[tuple[tuple[str, ...], tuple[str, ...]], ...]] = (
    ((), _patterns("renovate.json", "renovate.json5", ".renovaterc", ".renovaterc.json",
                   ".renovaterc.json5")),
    ((".github",), _patterns("dependabot.yml", "dependabot.yaml", "renovate.json",
                             "renovate.json5")),
    ((".gitlab",), _patterns("renovate.json", "renovate.json5")),
)  # fmt: skip

# --- A.13 to A.15 Tooling ------------------------------------------------------------------------

_LINTER_CONFIG: Final = _patterns(
    "ruff.toml",
    ".ruff.toml",
    ".flake8",
    ".pylintrc",
    "pylintrc",
    ".isort.cfg",
    ".eslintrc",
    ".eslintrc.*",
    "eslint.config.*",
    ".prettierrc",
    ".prettierrc.*",
    "prettier.config.*",
    "biome.json",
    "biome.jsonc",
    ".golangci.yml",
    ".golangci.yaml",
    ".golangci.toml",
    ".golangci.json",
    "rustfmt.toml",
    ".rustfmt.toml",
    "clippy.toml",
    ".clippy.toml",
    ".rubocop.yml",
    ".clang-format",
    ".clang-tidy",
    ".stylelintrc",
    ".stylelintrc.*",
    "stylelint.config.*",
    ".scalafmt.conf",
    ".swiftlint.yml",
    ".swiftformat",
    "detekt.yml",
    ".markdownlint.*",
    "deno.json",
    "deno.jsonc",
)


def is_linter_config(name: str) -> bool:
    return _matches_any(name, _LINTER_CONFIG)


_LOCKFILES: Final = _patterns(
    "poetry.lock",
    "uv.lock",
    "Pipfile.lock",
    "pdm.lock",
    "pylock.toml",
    "pylock.*.toml",
    "package-lock.json",
    "npm-shrinkwrap.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lock",
    "bun.lockb",
    "deno.lock",
    "Cargo.lock",
    "go.sum",
    "Gemfile.lock",
    "composer.lock",
    "mix.lock",
    "Package.resolved",
    "pubspec.lock",
    "packages.lock.json",
    "gradle.lockfile",
    "conda-lock.yml",
    "flake.lock",
    "Manifest.toml",
)


def is_lockfile(name: str) -> bool:
    return _matches_any(name, _LOCKFILES)


def is_requirements_file(name: str) -> bool:
    """``requirements*.txt`` (MNT-004)."""
    return _matches_any(name, _patterns("requirements*.txt"))


_TYPE_CHECKER_CONFIG: Final = _patterns(
    "mypy.ini", ".mypy.ini", "pyrightconfig.json", "tsconfig.json", ".flowconfig"
)


def is_type_checker_config(name: str) -> bool:
    return _matches_any(name, _TYPE_CHECKER_CONFIG)


_PRE_COMMIT: Final = _patterns(
    ".pre-commit-config.yaml",
    ".pre-commit-config.yml",
    "lefthook.yml",
    "lefthook.yaml",
    ".lefthook.yml",
    ".lefthook.yaml",
)
HUSKY: Final = name_key(".husky")


def is_pre_commit_config(name: str) -> bool:
    return _matches_any(name, _PRE_COMMIT)


# --- Read scheduling and retention (SPECIFICATION.md Section 5.5) ---------------------------


def _key_parts(path: RelPath) -> tuple[str, ...]:
    return tuple(name_key(part) for part in path.parts)


def is_ci_file(path: RelPath) -> bool:
    """Whether ``path`` is a CI file of Appendix A.9 (by name only)."""
    parent = _key_parts(path.parent)
    for location, patterns in CI_LOCATIONS:
        if parent == _keys_tuple(location) and _matches_any(path.name, patterns):
            return True
    return False


def _keys_tuple(names: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(name_key(name) for name in names)


_ROOT_PRIORITY_PREDICATES: Final = (
    is_readme,
    is_license,
    is_changelog,
    is_contributing,
    is_security_policy,
    is_manifest,
    is_test_config,
    is_coverage_config,
    is_release_config,
    is_linter_config,
    is_lockfile,
    is_requirements_file,
    is_type_checker_config,
    is_pre_commit_config,
)
_ROOT_PRIORITY_KEYS: Final = frozenset({GITIGNORE, GITATTRIBUTES, EDITORCONFIG})


def is_priority(path: RelPath) -> bool:
    """Files whose path matches a recognized name of Appendix A; read first (Section 5.5)."""
    parent = _key_parts(path.parent)
    name = path.name
    if not parent and (
        name_key(name) in _ROOT_PRIORITY_KEYS
        or any(predicate(name) for predicate in _ROOT_PRIORITY_PREDICATES)
    ):
        return True
    if parent == ("docs",) and is_changelog(name):
        return True
    if parent in (("docs",), (".github",)) and (is_contributing(name) or is_security_policy(name)):
        return True
    if parent == (".github",) and is_coverage_config(name, in_github=True):
        return True
    if parent == ("tests",) and name_key(name) == CONFTEST:
        return True
    for location, patterns in DEPENDENCY_UPDATE_LOCATIONS:
        if parent == _keys_tuple(location) and _matches_any(name, patterns):
            return True
    return is_ci_file(path)


_RETAINED_ROOT: Final = _patterns(
    ".gitignore",
    ".gitattributes",
    "pyproject.toml",
    "setup.cfg",
    "tox.ini",
    "package.json",
    "requirements*.txt",
    "jest.config.*",
    "vitest.config.*",
)


def needs_content(path: RelPath) -> bool:
    """Files whose content a rule reads; the analyzer retains the content of these only."""
    if path.depth == 1:
        name = path.name
        if is_readme(name) or is_license(name) or _matches_any(name, _RETAINED_ROOT):
            return True
    return is_ci_file(path)
