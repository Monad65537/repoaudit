"""Packaging metadata checks (T-QA-002, T-QA-003)."""

import importlib.metadata
import tomllib

import pytest

import repoaudit
from helpers.doc_tables import REPO_ROOT

PYPROJECT = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))


@pytest.mark.trace("T-QA-002")
def test_no_runtime_dependencies() -> None:
    project = PYPROJECT["project"]
    assert project["dependencies"] == []
    assert "optional-dependencies" not in project


@pytest.mark.trace("T-QA-002")
def test_installed_distribution_has_no_requirements() -> None:
    assert importlib.metadata.requires("repoaudit") in (None, [])


@pytest.mark.trace("T-QA-002")
def test_project_metadata() -> None:
    project = PYPROJECT["project"]
    assert project["name"] == "repoaudit"
    assert project["requires-python"] == ">=3.12"
    assert project["license"] == "MIT"
    assert project["license-files"] == ["LICENSE"]
    assert project["scripts"] == {"repoaudit": "repoaudit.cli:main"}
    assert project["dynamic"] == ["version"]


@pytest.mark.trace("T-QA-002")
def test_development_tools_are_limited_to_the_approved_set() -> None:
    """pytest, Ruff and (approved in Phase 5B.1) jsonschema; never a runtime dependency."""
    development = PYPROJECT["dependency-groups"]["dev"]
    names = sorted(requirement.split(">")[0].split("=")[0] for requirement in development)
    assert names == ["jsonschema", "pytest", "ruff"]
    assert set(PYPROJECT["dependency-groups"]) == {"dev"}


@pytest.mark.trace("T-QA-003")
def test_version() -> None:
    assert repoaudit.__version__ == "0.1.0"
    assert importlib.metadata.version("repoaudit") == "0.1.0"


@pytest.mark.trace("T-QA-003")
def test_python_version_pin() -> None:
    assert (REPO_ROOT / ".python-version").read_text(encoding="utf-8") == "3.12\n"
