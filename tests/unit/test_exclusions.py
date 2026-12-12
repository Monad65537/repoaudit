"""Directory exclusions (T-SCN-002, T-SCN-003, T-SCN-004)."""

import errno
import os
from pathlib import Path

import pytest

from helpers.fault_injection import LstatPatch, force_path_mode, raising
from helpers.repo_builder import build
from repoaudit.models import ExclusionGroup, SkipReason
from repoaudit.paths import RelPath, validate_root
from repoaudit.scanner import scan

# SPECIFICATION.md Section 5.3, restated literally.
EXCLUDED_NAMES = {
    "version_control": [".git", ".hg", ".svn", ".bzr", "_darcs", ".jj"],
    "virtual_environment": [".venv", "venv", ".virtualenv", "virtualenv", ".conda"],
    "dependencies": [
        "node_modules",
        "bower_components",
        "jspm_packages",
        "vendor",
        ".bundle",
        ".yarn",
        ".pnpm-store",
        "site-packages",
    ],
    "caches": [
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
    ],
    "generated_artifacts": [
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
        "pkg.egg-info",
    ],
}
ALL_EXCLUDED = [(group, name) for group, names in EXCLUDED_NAMES.items() for name in names]


def inventory_of(root: Path):
    return scan(validate_root(str(root)))


def displayed(paths) -> list[str]:
    return [path.display() for path in paths]


@pytest.mark.trace("T-SCN-002")
@pytest.mark.parametrize(("group", "name"), ALL_EXCLUDED)
def test_excluded_names_are_recorded_and_not_traversed(
    tmp_path: Path, group: str, name: str
) -> None:
    root = build(
        tmp_path / "repo",
        {
            name: {"inside.txt": "x", "sub": {"deep.txt": "y"}},
            "src": {name.upper(): {"inside.txt": "x"}},
            "keep.txt": "z",
        },
    )
    inventory = inventory_of(root)
    excluded = {item.path.display(): item.group.value for item in inventory.excluded}
    assert excluded == {name: group, f"src/{name.upper()}": group}
    recorded = displayed(entry.path for entry in inventory.entries)
    assert recorded == sorted(
        ["keep.txt", name, "src", f"src/{name.upper()}"], key=lambda s: tuple(s.split("/"))
    )
    skipped = {(skip.path.display(), skip.reason) for skip in inventory.skips}
    assert (name, SkipReason.EXCLUDED) in skipped
    assert inventory.complete  # an exclusion is policy, not a coverage gap
    assert inventory.statistics.directories_excluded == 2


@pytest.mark.trace("T-SCN-002")
def test_names_that_only_resemble_exclusions_are_traversed(tmp_path: Path) -> None:
    root = build(
        tmp_path / "repo",
        {
            "builds": {"a.txt": "x"},
            "my-venv": {"a.txt": "x"},
            "egg-info": {"a.txt": "x"},
            "bin": {"a.txt": "x"},  # no sibling .NET project
            "build.txt": "a file, not a directory",
        },
    )
    inventory = inventory_of(root)
    assert inventory.excluded == ()
    assert "bin/a.txt" in displayed(entry.path for entry in inventory.entries)


@pytest.mark.trace("T-SCN-002")
@pytest.mark.parametrize("project", ["App.csproj", "lib.FSPROJ", "x.vbproj"])
def test_bin_and_obj_are_excluded_next_to_a_dotnet_project(tmp_path: Path, project: str) -> None:
    root = build(
        tmp_path / "repo",
        {project: "<Project />", "bin": {"a.dll": b"\x00"}, "Obj": {"b": "x"}, "src": {"bin": {}}},
    )
    inventory = inventory_of(root)
    assert {(item.path.display(), item.group) for item in inventory.excluded} == {
        ("bin", ExclusionGroup.GENERATED_ARTIFACTS),
        ("Obj", ExclusionGroup.GENERATED_ARTIFACTS),
    }
    assert inventory.entry(RelPath(("src", "bin"))) is not None  # no project in src/


@pytest.mark.trace("T-SCN-003")
def test_directory_with_pyvenv_cfg_is_excluded(tmp_path: Path) -> None:
    root = build(
        tmp_path / "repo",
        {
            "env-a": {"pyvenv.cfg": "home = /usr", "lib": {"x.py": "x"}},
            "env-b": {"PyVenv.CFG": "", "x.py": "x"},
            "not-env": {"pyvenv.cfg.bak": "", "x.py": "x"},
        },
    )
    inventory = inventory_of(root)
    assert {(item.path.display(), item.group) for item in inventory.excluded} == {
        ("env-a", ExclusionGroup.VIRTUAL_ENVIRONMENT),
        ("env-b", ExclusionGroup.VIRTUAL_ENVIRONMENT),
    }
    recorded = displayed(entry.path for entry in inventory.entries)
    assert recorded == ["env-a", "env-b", "not-env", "not-env/pyvenv.cfg.bak", "not-env/x.py"]
    # The marker directory's listing was examined (and counted) but contributes no entries.
    assert inventory.statistics.entries_examined == 3 + 2 + 2 + 2


@pytest.mark.trace("T-SCN-003")
@pytest.mark.parametrize("root_name", ["venv", "build", "node_modules"])
def test_root_is_never_excluded(tmp_path: Path, root_name: str) -> None:
    root = build(tmp_path / root_name, {"pyvenv.cfg": "", "a.txt": "x"})
    inventory = inventory_of(root)
    assert inventory.excluded == ()
    assert displayed(entry.path for entry in inventory.entries) == ["a.txt", "pyvenv.cfg"]
    assert inventory.root.name == root_name


@pytest.mark.trace("T-SCN-004")
def test_git_directory_is_excluded_and_detected(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", {".git": {"config": "[core]", "HEAD": "ref"}, "a.txt": "x"})
    inventory = inventory_of(root)
    assert inventory.vcs == "git"
    assert displayed(item.path for item in inventory.excluded) == [".git"]
    assert inventory.entry(RelPath((".git", "config"))) is None


@pytest.mark.trace("T-SCN-004")
def test_git_file_is_recorded_detected_and_not_readable(tmp_path: Path) -> None:
    from repoaudit.reader import FileReader

    root = build(tmp_path / "repo", {".git": "gitdir: ../elsewhere", "sub": {".GIT": "x"}})
    inventory = inventory_of(root)
    assert inventory.vcs == "git"
    assert [entry.path.display() for entry in inventory.readable_files()] == []
    reader = FileReader(inventory)
    for path in (RelPath((".git",)), RelPath(("sub", ".GIT"))):
        with pytest.raises(ValueError, match="not a readable regular file"):
            reader.read(path)
    assert reader.statistics.bytes_read == 0


@pytest.mark.trace("T-SCN-004")
def test_vcs_is_null_without_a_root_git_entry(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", {"sub": {".git": {"HEAD": "x"}}, "a.txt": "x"})
    assert inventory_of(root).vcs is None


@pytest.mark.trace("T-SCN-003", "T-SCN-014")
def test_gaps_inside_a_virtual_environment_are_discarded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression: an inaccessible entry inside a directory that is then excluded because it
    contains ``pyvenv.cfg`` must not make the scan incomplete (simulated EACCES)."""
    force_path_mode(monkeypatch)
    root = build(tmp_path / "repo", {"env": {"pyvenv.cfg": "home = x", "locked": "x"}})
    validated = validate_root(str(root))
    monkeypatch.setattr(
        os,
        "lstat",
        LstatPatch().on(
            root.resolve() / "env" / "locked", raising(PermissionError(errno.EACCES, "denied"))
        ),
    )
    inventory = scan(validated)
    assert [(skip.path.display(), skip.reason.value) for skip in inventory.skips] == [
        ("env", "excluded")
    ]
    assert inventory.complete
