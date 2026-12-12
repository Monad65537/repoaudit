"""Evidence collection and enforcement for the CI workflow (Phase 5B, release gates).

Run with ``uv run --locked python .github/scripts/ci_evidence.py <command> ...``.
Standard library only, except ``smoke``, which uses the development-only ``jsonschema``.
Every file it writes goes to the evidence directory given on the command line, which the
workflow places outside the checkout so that it is never part of a self-audit.

Commands:

- ``environment``: record the platform, interpreter and run identity; fail if the
  interpreter is not the requested minor version, if the installed distribution declares
  runtime requirements, or if the access mode is not the one the platform must use.
- ``junit``: check that a pytest JUnit report is fresh (written, and its run started, no
  earlier than ``--not-before``, a time recorded before pytest ran) and internally
  consistent (its totals equal its test cases); copy it without host name and time stamp;
  print its totals and skip reasons. With ``--require-posix``, fail unless every required
  real POSIX test (T-RG-001) was collected exactly once and passed, and the module has no
  unlisted test. A stale, truncated or edited report therefore fails instead of passing.
- ``smoke``: check the public CLI's self-audit outputs (encoding, line endings, schema).
"""

import argparse
import importlib.metadata
import json
import os
import platform
import sys
import xml.etree.ElementTree as ElementTree
from datetime import datetime
from pathlib import Path

# The real POSIX tests of tests/acceptance/test_posix_access.py (T-RG-001). Each must pass on
# Linux and macOS; a skip, failure, error or missing test fails the job (RG-1).
REQUIRED_POSIX_TESTS = (
    "test_descriptor_relative_access_is_active",
    "test_intermediate_directory_replaced_by_symlink",
    "test_final_component_replaced_by_symlink",
    "test_root_replaced_by_symlink_after_validation",
    "test_directory_replaced_by_symlink_while_listed",
    "test_fifo_substituted_for_a_file_is_not_read",
    "test_ancestor_made_unreadable_after_scan",
    "test_descriptors_are_released",
    "test_deep_tree_is_scanned_with_bounded_descriptors",
)
POSIX_MODULE = "test_posix_access"
RUN_VARIABLES = (
    "GITHUB_REPOSITORY",
    "GITHUB_SHA",
    "GITHUB_REF",
    "GITHUB_EVENT_NAME",
    "GITHUB_WORKFLOW_REF",
    "GITHUB_RUN_ID",
    "GITHUB_RUN_NUMBER",
    "GITHUB_RUN_ATTEMPT",
    "GITHUB_JOB",
    "RUNNER_OS",
    "RUNNER_ARCH",
    "MATRIX_OS",
    "MATRIX_PYTHON",
    "UV_VERSION",
)


class EvidenceError(Exception):
    """A release-gate condition is not met."""


def _emit(data: object) -> None:
    sys.stdout.write(json.dumps(data, indent=2, sort_keys=True) + "\n")


def _write_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def environment(arguments: argparse.Namespace) -> None:
    from repoaudit.scanner import POSIX, descriptor_access, require_supported_platform

    record = {
        "platform": platform.platform(),
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "python_bits": 64 if sys.maxsize > 2**32 else 32,
        "filesystem_encoding": sys.getfilesystemencoding(),
        "stdout_encoding": getattr(sys.stdout, "encoding", None),
        "repoaudit_version": importlib.metadata.version("repoaudit"),
        "repoaudit_requires": importlib.metadata.requires("repoaudit") or [],
        "posix": POSIX,
        "descriptor_access": descriptor_access(),
        "run": {name: os.environ.get(name) for name in RUN_VARIABLES},
    }
    _write_json(arguments.out / "environment.json", record)
    _emit(record)
    expected = arguments.expected_python
    actual = f"{sys.version_info.major}.{sys.version_info.minor}"
    if actual != expected:
        raise EvidenceError(f"interpreter {actual} is not the requested Python {expected}")
    if record["repoaudit_requires"]:
        raise EvidenceError("the installed distribution declares runtime requirements")
    if POSIX and not (descriptor_access() and require_supported_platform()):
        raise EvidenceError("descriptor-relative access is not active on this POSIX runner")
    if not POSIX and require_supported_platform():
        raise EvidenceError("descriptor-relative access selected on a non-POSIX platform")


def _cases(root: ElementTree.Element) -> list[dict[str, object]]:
    cases = []
    for case in root.iter("testcase"):
        outcome, detail = "passed", None
        for child in case:
            if child.tag in ("skipped", "failure", "error"):
                outcome, detail = child.tag, child.get("message")
                break
        cases.append(
            {
                "classname": case.get("classname", ""),
                "name": case.get("name", ""),
                "time": float(case.get("time", "0") or 0),
                "outcome": outcome,
                "detail": detail,
            }
        )
    return cases


def _integrity_problems(root: ElementTree.Element, report: Path, not_before: float) -> list[str]:
    """Reasons why a report is not a fresh, consistent pytest result (empty when it is)."""
    problems = []
    suites = list(root.iter("testsuite"))
    if not suites:
        problems.append("the report contains no test suite")
    if report.stat().st_mtime < not_before:
        problems.append("the report file predates this run")
    for suite in suites:
        stamp = suite.get("timestamp") or ""
        try:
            started = datetime.fromisoformat(stamp)
        except ValueError:
            started = None
        if started is None or started.tzinfo is None:
            problems.append(f"suite time stamp {stamp!r} is missing or has no time zone")
        elif started.timestamp() < not_before:
            problems.append(f"suite started at {stamp}, before this run")
        cases = suite.findall("testcase")
        counts = {
            "tests": len(cases),
            "skipped": sum(len(case.findall("skipped")) for case in cases),
            "failures": sum(len(case.findall("failure")) for case in cases),
            "errors": sum(len(case.findall("error")) for case in cases),
        }
        for attribute, actual in counts.items():
            if suite.get(attribute) != str(actual):
                problems.append(f"suite {attribute}={suite.get(attribute)!r}, cases give {actual}")
    return problems


def junit(arguments: argparse.Namespace) -> None:
    # The report was produced by pytest earlier in the same job, not by untrusted input.
    tree = ElementTree.parse(arguments.report)  # noqa: S314
    problems = _integrity_problems(tree.getroot(), arguments.report, arguments.not_before)
    for suite in tree.getroot().iter("testsuite"):
        for attribute in ("hostname", "timestamp"):
            suite.attrib.pop(attribute, None)
    tree.write(arguments.out / f"junit-{arguments.name}.xml", encoding="utf-8")
    cases = _cases(tree.getroot())
    totals = {
        outcome: sum(case["outcome"] == outcome for case in cases)
        for outcome in ("passed", "failure", "error", "skipped")
    }
    skips: dict[str, int] = {}
    for case in cases:
        if case["outcome"] == "skipped":
            skips[str(case["detail"])] = skips.get(str(case["detail"]), 0) + 1
    summary = {
        "name": arguments.name,
        "collected": len(cases),
        "totals": totals,
        "duration_seconds": round(sum(float(case["time"]) for case in cases), 2),
        "skip_reasons": dict(sorted(skips.items())),
        "integrity_problems": problems,
    }
    if arguments.require_posix:
        outcomes: dict[str, list[str]] = {}
        for case in cases:
            if str(case["classname"]).rsplit(".", 1)[-1] == POSIX_MODULE:
                outcomes.setdefault(str(case["name"]), []).append(str(case["outcome"]))
        summary["required_posix"] = {
            name: (
                "missing"
                if name not in outcomes
                else outcomes[name][0]
                if len(outcomes[name]) == 1
                else "duplicated"
            )
            for name in REQUIRED_POSIX_TESTS
        }
        summary["unlisted_posix"] = sorted(set(outcomes) - set(REQUIRED_POSIX_TESTS))
    _write_json(arguments.out / f"summary-{arguments.name}.json", summary)
    _emit(summary)
    if problems:
        raise EvidenceError(f"the {arguments.name} JUnit report is not trustworthy: {problems}")
    if arguments.require_posix:
        unmet = {k: v for k, v in summary["required_posix"].items() if v != "passed"}
        if unmet:
            raise EvidenceError(f"RG-1 release blocker: required real POSIX tests {unmet}")
        if summary["unlisted_posix"]:
            raise EvidenceError("the POSIX test module and REQUIRED_POSIX_TESTS differ")


def smoke(arguments: argparse.Namespace) -> None:
    from jsonschema import Draft202012Validator

    directory: Path = arguments.directory
    for name in ("self-audit.txt", "self-audit.json", "self-audit.md", "output.json"):
        data = (directory / name).read_bytes()
        data.decode("utf-8")
        if data.startswith(b"\xef\xbb\xbf") or b"\r" in data or not data.endswith(b"\n"):
            raise EvidenceError(f"{name}: not UTF-8 without BOM with LF line endings")
        if data.endswith(b"\n\n"):
            raise EvidenceError(f"{name}: more than one final newline")
    schema = json.loads(Path("docs/report.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    report = json.loads((directory / "self-audit.json").read_text(encoding="utf-8"))
    Draft202012Validator(schema).validate(report)
    if (directory / "output.json").read_bytes() != (directory / "self-audit.json").read_bytes():
        raise EvidenceError("--output and standard output differ")
    summary = report["summary"]
    result = {
        "score": summary["score"],
        "score_upper_bound": summary["score_upper_bound"],
        "scan_complete": summary["scan_complete"],
        "rules": {rule["id"]: rule["status"] for rule in report["rules"]},
    }
    _write_json(arguments.out / "self-audit-summary.json", result)
    _emit(result)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    env = commands.add_parser("environment")
    env.add_argument("--expected-python", required=True)
    env.add_argument("--out", type=Path, required=True)
    report = commands.add_parser("junit")
    report.add_argument("name")
    report.add_argument("report", type=Path)
    report.add_argument("--out", type=Path, required=True)
    report.add_argument("--not-before", type=float, required=True)
    report.add_argument("--require-posix", action="store_true")
    check = commands.add_parser("smoke")
    check.add_argument("directory", type=Path)
    check.add_argument("--out", type=Path, required=True)
    arguments = parser.parse_args()
    arguments.out.mkdir(parents=True, exist_ok=True)
    handler = {"environment": environment, "junit": junit, "smoke": smoke}[arguments.command]
    try:
        handler(arguments)
    except EvidenceError as error:
        sys.stderr.write(f"::error::{error}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
