"""Directory exclusion rules (SPECIFICATION.md Section 5.3).

Matching is case-insensitive on NFC-normalized names, on every platform.
"""

from collections.abc import Iterable
from typing import Final

from repoaudit.models import ExclusionGroup
from repoaudit.paths import name_key


def _keys(*names: str) -> frozenset[str]:
    return frozenset(name_key(name) for name in names)


_GROUPS: Final[tuple[tuple[ExclusionGroup, frozenset[str]], ...]] = (
    (ExclusionGroup.VERSION_CONTROL, _keys(".git", ".hg", ".svn", ".bzr", "_darcs", ".jj")),
    (
        ExclusionGroup.VIRTUAL_ENVIRONMENT,
        _keys(".venv", "venv", ".virtualenv", "virtualenv", ".conda"),
    ),
    (
        ExclusionGroup.DEPENDENCIES,
        _keys(
            "node_modules",
            "bower_components",
            "jspm_packages",
            "vendor",
            ".bundle",
            ".yarn",
            ".pnpm-store",
            "site-packages",
        ),
    ),
    (
        ExclusionGroup.CACHES,
        _keys(
            "__pycache__",
            ".pytest_cache",
            ".mypy_cache",
            ".ruff_cache",
            ".hypothesis",
            ".tox",
            ".nox",
            ".cache",
            ".gradle",
            ".ipynb_checkpoints",
            ".parcel-cache",
            ".turbo",
            ".sass-cache",
            ".eggs",
        ),
    ),
    (
        ExclusionGroup.GENERATED_ARTIFACTS,
        _keys(
            "build",
            "dist",
            "target",
            "out",
            "htmlcov",
            "coverage",
            ".next",
            ".nuxt",
            ".svelte-kit",
            ".terraform",
            ".serverless",
        ),
    ),
)

_DOTNET_OUTPUT_DIRECTORIES: Final = _keys("bin", "obj")
_DOTNET_PROJECT_SUFFIXES: Final = (".csproj", ".fsproj", ".vbproj")
_EGG_INFO_SUFFIX: Final = ".egg-info"
VENV_MARKER_KEY: Final = name_key("pyvenv.cfg")


def has_dotnet_project(regular_file_names: Iterable[str]) -> bool:
    """Whether a listing contains a ``*.csproj``, ``*.fsproj`` or ``*.vbproj`` regular file."""
    return any(name_key(name).endswith(_DOTNET_PROJECT_SUFFIXES) for name in regular_file_names)


def exclusion_group(name: str, *, sibling_dotnet_project: bool) -> ExclusionGroup | None:
    """Return the exclusion group of a directory named ``name``, or ``None``.

    ``sibling_dotnet_project`` tells whether the directory's parent listing contains a
    .NET project file, which makes ``bin`` and ``obj`` generated-artifact directories.
    The ``pyvenv.cfg`` marker is handled by the scanner because it needs the directory's
    own listing.
    """
    key = name_key(name)
    for group, keys in _GROUPS:
        if key in keys:
            return group
    if key.endswith(_EGG_INFO_SUFFIX):
        return ExclusionGroup.GENERATED_ARTIFACTS
    if sibling_dotnet_project and key in _DOTNET_OUTPUT_DIRECTORIES:
        return ExclusionGroup.GENERATED_ARTIFACTS
    return None
