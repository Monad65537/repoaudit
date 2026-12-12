"""AST scan of ``src/`` for forbidden imports and calls (T-SAF-004, SPECIFICATION.md 11.1)."""

import ast
from pathlib import Path

import pytest

from helpers.doc_tables import REPO_ROOT

pytestmark = pytest.mark.trace("T-SAF-004")

SOURCE_ROOT = REPO_ROOT / "src" / "repoaudit"

# Modules that execute code, deserialize objects, load native code or access the network.
FORBIDDEN_MODULES = {
    "asyncio",
    "ctypes",
    "ftplib",
    "http",
    "imaplib",
    "importlib",
    "marshal",
    "multiprocessing",
    "pickle",
    "poplib",
    "pty",
    "runpy",
    "shelve",
    "smtplib",
    "socket",
    "socketserver",
    "ssl",
    "subprocess",
    "urllib.request",
    "webbrowser",
    "xmlrpc",
    "zipimport",
}
FORBIDDEN_BUILTINS = {"eval", "exec", "compile", "__import__", "breakpoint"}
FORBIDDEN_OS_FUNCTIONS = {"system", "popen", "startfile", "fork", "forkpty", "posix_spawn"}
FORBIDDEN_OS_PREFIXES = ("exec", "spawn")


def _is_forbidden_module(name: str) -> bool:
    return any(name == module or name.startswith(f"{module}.") for module in FORBIDDEN_MODULES)


def _violations(path: Path, base: Path = REPO_ROOT) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found = []
    for node in ast.walk(tree):
        location = f"{path.relative_to(base).as_posix()}:{getattr(node, 'lineno', 0)}"
        if isinstance(node, ast.Import):
            found += [
                f"{location} import {alias.name}"
                for alias in node.names
                if _is_forbidden_module(alias.name)
            ]
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            names = [node.module, *(f"{node.module}.{alias.name}" for alias in node.names)]
            if any(_is_forbidden_module(name) for name in names):
                found.append(f"{location} from {node.module} import ...")
            if node.module == "os":
                found += [
                    f"{location} from os import {alias.name}"
                    for alias in node.names
                    if alias.name in FORBIDDEN_OS_FUNCTIONS
                    or alias.name.startswith(FORBIDDEN_OS_PREFIXES)
                ]
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_BUILTINS:
            found.append(f"{location} {node.id}")
        elif (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id == "os"
            and (node.attr in FORBIDDEN_OS_FUNCTIONS or node.attr.startswith(FORBIDDEN_OS_PREFIXES))
        ):
            found.append(f"{location} os.{node.attr}")
    return found


def test_source_tree_is_not_empty() -> None:
    assert len(list(SOURCE_ROOT.rglob("*.py"))) >= 8


def test_no_forbidden_imports_or_calls_in_src() -> None:
    violations = []
    for path in sorted(SOURCE_ROOT.rglob("*.py")):
        violations += _violations(path)
    assert violations == []


@pytest.mark.parametrize(
    "snippet",
    [
        "import subprocess",
        "import urllib.request",
        "from urllib import request",
        "from http.client import HTTPConnection",
        "import importlib.util",
        "from os import system",
        "os.execv('x', [])",
        "os.spawnl(0, 'x')",
        "os.startfile('x')",
        "eval('1')",
        "exec('x = 1')",
        "__import__('socket')",
    ],
)
def test_scanner_detects_forbidden_constructs(snippet: str, tmp_path: Path) -> None:
    module = tmp_path / "forbidden.py"
    module.write_text(snippet + "\n", encoding="utf-8")
    assert _violations(module, tmp_path) != []


@pytest.mark.parametrize(
    "snippet",
    ["import os", "import urllib.parse", "os.scandir('.')", "import re", "from os import fspath"],
)
def test_scanner_allows_permitted_constructs(snippet: str, tmp_path: Path) -> None:
    module = tmp_path / "allowed.py"
    module.write_text(snippet + "\n", encoding="utf-8")
    assert _violations(module, tmp_path) == []
