"""Built distributions and the installed package (T-PKG-001, T-PKG-002).

The tests never build or download anything: building needs the build backend, which is
not a development dependency. A release build (``uv build`` with the hash-pinned
``.github/build-constraints.txt``) writes the sdist and the wheel to a directory, and
``REPOAUDIT_DIST_DIR`` names it. Without that variable the tests skip, unless
``REPOAUDIT_REQUIRE_DIST=1`` (set by CI), which turns the absence into a failure.

All tests are real: they read the actual archives, create a real virtual environment with
the standard library's ``venv`` (with its bundled, offline ``pip``) and run the installed
console script and module from a directory outside the source checkout.
"""

import email.message
import email.parser
import hashlib
import json
import os
import subprocess
import sys
import tarfile
import zipfile
from base64 import urlsafe_b64encode
from pathlib import Path, PurePosixPath

import pytest

from helpers.doc_tables import REPO_ROOT
from helpers.fixture_repositories import mixed_tree
from helpers.repo_builder import build
from repoaudit import secrets
from repoaudit.models import Encoding

VERSION = "0.1.0"
WHEEL_NAME = f"repoaudit-{VERSION}-py3-none-any.whl"
SDIST_NAME = f"repoaudit-{VERSION}.tar.gz"
DIST_INFO = f"repoaudit-{VERSION}.dist-info"
SDIST_ROOT = f"repoaudit-{VERSION}"
SOURCE_PACKAGE = REPO_ROOT / "src" / "repoaudit"
# Files of the source package that the distributions must carry (no bytecode caches).
PACKAGE_FILES = sorted(
    path.relative_to(SOURCE_PACKAGE).as_posix()
    for path in SOURCE_PACKAGE.rglob("*")
    if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
)
SDIST_EXTRA = {
    "LICENSE",
    "PKG-INFO",
    "README.md",
    "pyproject.toml",
    "setup.cfg",
    "src/repoaudit.egg-info/PKG-INFO",
    "src/repoaudit.egg-info/SOURCES.txt",
    "src/repoaudit.egg-info/dependency_links.txt",
    "src/repoaudit.egg-info/entry_points.txt",
    "src/repoaudit.egg-info/top_level.txt",
}
DEVELOPMENT_TOOLS = ("pytest", "ruff", "jsonschema", "setuptools")


def _dist_dir() -> Path:
    value = os.environ.get("REPOAUDIT_DIST_DIR", "")
    if not value:
        if os.environ.get("REPOAUDIT_REQUIRE_DIST") == "1":
            pytest.fail("REPOAUDIT_REQUIRE_DIST=1 but REPOAUDIT_DIST_DIR is not set")
        pytest.skip("no built distributions supplied (set REPOAUDIT_DIST_DIR)")
    directory = Path(value)
    # uv build also writes a ``.gitignore`` containing ``*`` into its output directory.
    names = sorted(path.name for path in directory.iterdir() if path.name != ".gitignore")
    assert names == sorted([SDIST_NAME, WHEEL_NAME])
    return directory


@pytest.fixture(scope="module")
def dist_dir() -> Path:
    return _dist_dir()


def _metadata(text: str) -> email.message.Message:
    return email.parser.Parser().parsestr(text)


def _assert_core_metadata(text: str) -> None:
    # setuptools writes metadata files in text mode, so a build on Windows has CRLF line
    # endings there (release builds run on Linux); the fields are otherwise identical.
    metadata = _metadata(text.replace("\r\n", "\n"))
    assert metadata["Metadata-Version"] == "2.4"
    assert metadata["Name"] == "repoaudit"
    assert metadata["Version"] == VERSION
    assert metadata["Requires-Python"] == ">=3.12"
    assert metadata["License-Expression"] == "MIT"
    assert metadata.get_all("License-File") == ["LICENSE"]
    assert metadata.get_all("Requires-Dist") is None
    assert metadata.get_all("Provides-Extra") is None
    assert metadata["Description-Content-Type"] == "text/markdown"
    assert metadata.get_payload() == (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    classifiers = metadata.get_all("Classifier")
    assert "Development Status :: 3 - Alpha" in classifiers
    assert "Programming Language :: Python :: 3.12" in classifiers
    assert not any(c.startswith("License ::") for c in classifiers)  # PEP 639 expression


def _assert_confidential(name: str, data: bytes) -> None:
    """No secret-pattern match and no path of the build machine in any member."""
    scan = secrets.scan(data, Encoding.UTF_8, max_hits=1)
    assert scan.total == 0, f"{name}: secret pattern {[h.pattern_id for h in scan.hits]}"
    for marker in {str(REPO_ROOT), REPO_ROOT.as_posix(), str(Path.home())}:
        assert marker.encode() not in data, f"{name} contains a build-machine path"


@pytest.mark.trace("T-PKG-001")
def test_wheel_contents_and_metadata(dist_dir: Path) -> None:
    """Real: the wheel holds exactly the ``repoaudit`` package and valid metadata."""
    with zipfile.ZipFile(dist_dir / WHEEL_NAME) as wheel:
        names = wheel.namelist()
        assert len(names) == len(set(names))
        package = sorted(n.removeprefix("repoaudit/") for n in names if n.startswith("repoaudit/"))
        assert package == PACKAGE_FILES
        assert "py.typed" in package
        assert sorted(n for n in names if not n.startswith("repoaudit/")) == [
            f"{DIST_INFO}/{name}"
            for name in (
                "METADATA",
                "RECORD",
                "WHEEL",
                "entry_points.txt",
                "licenses/LICENSE",
                "top_level.txt",
            )
        ]
        for name in package:
            assert wheel.read(f"repoaudit/{name}") == (SOURCE_PACKAGE / name).read_bytes(), name
        _assert_core_metadata(wheel.read(f"{DIST_INFO}/METADATA").decode("utf-8"))
        assert wheel.read(f"{DIST_INFO}/licenses/LICENSE") == (REPO_ROOT / "LICENSE").read_bytes()
        assert b"Copyright (c) 2026 Monad" in wheel.read(f"{DIST_INFO}/licenses/LICENSE")
        wheel_info = _metadata(wheel.read(f"{DIST_INFO}/WHEEL").decode("utf-8"))
        assert (wheel_info["Root-Is-Purelib"], wheel_info["Tag"]) == ("true", "py3-none-any")
        assert wheel.read(f"{DIST_INFO}/entry_points.txt").decode().split() == [
            "[console_scripts]",
            "repoaudit",
            "=",
            "repoaudit.cli:main",
        ]
        assert wheel.read(f"{DIST_INFO}/top_level.txt") == b"repoaudit\n"
        record = wheel.read(f"{DIST_INFO}/RECORD").decode("utf-8").splitlines()
        assert sorted(line.split(",")[0] for line in record) == sorted(names)
        for line in record:
            name, digest, size = line.split(",")
            if name == f"{DIST_INFO}/RECORD":
                assert (digest, size) == ("", "")
                continue
            data = wheel.read(name)
            expected = urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
            assert (digest, int(size)) == (f"sha256={expected}", len(data)), name
            _assert_confidential(name, data)


@pytest.mark.trace("T-PKG-001")
def test_sdist_contains_the_build_inputs_only(dist_dir: Path) -> None:
    """Real: the sdist holds the build inputs and the package sources, nothing else."""
    with tarfile.open(dist_dir / SDIST_NAME, "r:gz") as sdist:
        members = sdist.getmembers()
        files = {}
        for member in members:
            path = PurePosixPath(member.name)
            assert path.parts[0] == SDIST_ROOT, member.name
            assert ".." not in path.parts, member.name
            assert member.isfile() or member.isdir(), member.name
            if member.isfile():
                handle = sdist.extractfile(member)
                assert handle is not None
                files[path.relative_to(SDIST_ROOT).as_posix()] = handle.read()
    package = sorted(
        n.removeprefix("src/repoaudit/") for n in files if n.startswith("src/repoaudit/")
    )
    assert package == PACKAGE_FILES
    assert set(files) - {f"src/repoaudit/{n}" for n in package} == SDIST_EXTRA
    for name in ("LICENSE", "README.md", "pyproject.toml"):
        assert files[name] == (REPO_ROOT / name).read_bytes(), name
    for name in package:
        assert files[f"src/repoaudit/{name}"] == (SOURCE_PACKAGE / name).read_bytes(), name
    _assert_core_metadata(files["PKG-INFO"].decode("utf-8"))
    for name, data in files.items():
        _assert_confidential(name, data)


# --- Installed package ------------------------------------------------------------------


@pytest.fixture(scope="module")
def installed(dist_dir: Path, tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """A fresh virtual environment with only the wheel (and the bundled ``pip``)."""
    base = tmp_path_factory.mktemp("installed")
    environment = base / "env"
    run([sys.executable, "-m", "venv", str(environment)], cwd=base)
    scripts = environment / ("Scripts" if (environment / "Scripts").is_dir() else "bin")
    python = next(scripts / name for name in ("python.exe", "python") if (scripts / name).is_file())
    run(
        [str(python), "-m", "pip", "install", "--no-index", "--no-deps", "--no-cache-dir",
         "--disable-pip-version-check", "--quiet", str(dist_dir / WHEEL_NAME)],
        cwd=base,
    )  # fmt: skip
    console = next(
        scripts / name for name in ("repoaudit.exe", "repoaudit") if (scripts / name).is_file()
    )
    workdir = base / "work"
    workdir.mkdir()
    return {"python": python, "console": console, "workdir": workdir, "environment": environment}


def _clean_environment() -> dict[str, str]:
    removed = {"PYTHONPATH", "PYTHONHOME", "PYTHONSAFEPATH", "PYTHONSTARTUP", "VIRTUAL_ENV"}
    return {k: v for k, v in os.environ.items() if k not in removed and not k.startswith("UV_")}


def run(
    command: list[str], *, cwd: Path, expected: int = 0, stdin: bytes = b""
) -> subprocess.CompletedProcess[bytes]:
    result = subprocess.run(  # noqa: S603 - runs the interpreter and the installed tool
        command,
        cwd=cwd,
        env=_clean_environment(),
        input=stdin,
        capture_output=True,
        check=False,
        timeout=300,
    )
    assert result.returncode == expected, (command[1:], result.stdout[-2000:], result.stderr)
    return result


@pytest.mark.trace("T-PKG-002")
def test_installed_package_resolves_outside_the_checkout(installed: dict[str, Path]) -> None:
    """Real: the import comes from the environment, metadata is 0.1.0 with no
    requirements, development tools are absent and ``pip check`` is clean."""
    probe = (
        "import importlib.metadata as m, importlib.util as u, json, sys, repoaudit\n"
        "print(json.dumps({'file': repoaudit.__file__, 'version': repoaudit.__version__,\n"
        "  'metadata': m.version('repoaudit'), 'requires': m.requires('repoaudit'),\n"
        "  'scripts': [e.value for e in m.entry_points(group='console_scripts')\n"
        "              if e.name == 'repoaudit'],\n"
        f"  'tools': [t for t in {DEVELOPMENT_TOOLS!r} if u.find_spec(t)],\n"
        "  'path': sys.path}))\n"
    )
    found = json.loads(
        run([str(installed["python"]), "-c", probe], cwd=installed["workdir"]).stdout
    )
    location = Path(found["file"]).resolve()
    assert location.is_relative_to(installed["environment"].resolve())
    assert not location.is_relative_to(REPO_ROOT.resolve())
    assert not any(
        Path(entry).resolve() == (REPO_ROOT / "src").resolve() for entry in found["path"] if entry
    )
    assert (found["version"], found["metadata"], found["requires"]) == (VERSION, VERSION, None)
    assert found["scripts"] == ["repoaudit.cli:main"]
    assert found["tools"] == []
    check = [str(installed["python"]), "-m", "pip", "check", "--disable-pip-version-check"]
    assert b"No broken requirements" in run(check, cwd=installed["workdir"]).stdout


@pytest.mark.trace("T-PKG-002")
def test_installed_console_script_and_module(installed: dict[str, Path]) -> None:
    """Real: ``repoaudit`` and ``python -m repoaudit`` report the version and help."""
    workdir = installed["workdir"]
    for command in ([str(installed["console"])], [str(installed["python"]), "-m", "repoaudit"]):
        # argparse prints help and version through the text-mode stdout (CRLF on Windows).
        version = run([*command, "--version"], cwd=workdir).stdout
        assert version.splitlines() == [f"repoaudit {VERSION}".encode()]
        help_text = run([*command, "--help"], cwd=workdir).stdout
        assert help_text.startswith(b"usage: repoaudit")
        assert b"scan" in help_text


@pytest.mark.trace("T-PKG-002")
def test_installed_scan_formats_thresholds_and_output(
    installed: dict[str, Path], tmp_path: Path
) -> None:
    """Real: the installed tool audits a synthetic repository in all three formats, applies
    thresholds (exit 0 and 1), reports an operational error (exit 2) and writes ``--output``."""
    console, workdir = str(installed["console"]), installed["workdir"]
    root = build(tmp_path / "repo", mixed_tree())  # AF-MIXED: 45 points, complete
    report = json.loads(run([console, "scan", str(root), "--format", "json"], cwd=workdir).stdout)
    assert report["summary"]["score"] == 45
    assert report["summary"]["scan_complete"] is True
    assert report["tool"]["version"] == VERSION
    text = run([console, "scan", str(root)], cwd=workdir).stdout
    assert b"45" in text
    assert b"\r" not in text
    markdown = run([console, "scan", str(root), "--format", "markdown"], cwd=workdir).stdout
    assert markdown.startswith(b"# ")
    for output in (text, markdown):
        assert output.endswith(b"\n")
        assert not output.startswith(b"\xef\xbb\xbf")
        output.decode("utf-8")
    run([console, "scan", str(root), "--fail-under", "45"], cwd=workdir, expected=0)
    run([console, "scan", str(root), "--fail-under", "45.5"], cwd=workdir, expected=1)
    missing = run([console, "scan", str(tmp_path / "absent")], cwd=workdir, expected=2)
    assert missing.stdout == b""
    assert missing.stderr
    destination = tmp_path / "reports" / "report.json"
    destination.parent.mkdir()
    written = run(
        [console, "scan", str(root), "--format", "json", "--output", str(destination)], cwd=workdir
    )
    assert written.stdout == b""
    assert json.loads(destination.read_bytes()) == report
    inside = run(
        [console, "scan", str(root), "--output", str(root / "report.txt")], cwd=workdir, expected=2
    )
    assert inside.stderr
    assert not (root / "report.txt").exists()
    assert not destination.read_bytes().startswith(b"\xef\xbb\xbf")
