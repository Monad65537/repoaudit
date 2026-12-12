"""The CI evidence gate of ``.github/scripts/ci_evidence.py`` (T-XPL-005).

Real: each test writes a synthetic pytest JUnit report to ``tmp_path`` and runs the gate's
``junit`` command on it, so the RG-1 enforcement logic is checked locally even though the
real POSIX tests only run in CI. The reports are synthetic test data, not CI evidence.
"""

import argparse
import importlib.util
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from xml.sax.saxutils import quoteattr

import pytest

from helpers.doc_tables import REPO_ROOT

pytestmark = pytest.mark.trace("T-XPL-005")

_SPEC = importlib.util.spec_from_file_location(
    "ci_evidence", REPO_ROOT / ".github" / "scripts" / "ci_evidence.py"
)
assert _SPEC is not None
assert _SPEC.loader is not None
ci_evidence = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(ci_evidence)

REQUIRED = ci_evidence.REQUIRED_POSIX_TESTS
CLASSNAME = "tests.acceptance.test_posix_access"
NOT_BEFORE = 1_800_000_000.0  # a fixed time before every synthetic run below
STARTED = datetime.fromtimestamp(NOT_BEFORE + 5, UTC).astimezone().isoformat()


def report(
    tmp_path: Path,
    cases: list[tuple[str, str, str | None]],
    *,
    timestamp: str = STARTED,
    totals: dict[str, int] | None = None,
    modified: float = NOT_BEFORE + 60,
) -> Path:
    """A pytest-style JUnit report; ``cases`` are ``(classname, name, outcome)`` with
    outcome None (passed), "skipped", "failure" or "error"."""
    body = []
    for classname, name, outcome in cases:
        child = f'<{outcome} message="synthetic reason" />' if outcome else ""
        body.append(
            f'<testcase classname="{classname}" name="{name}" time="0.010">{child}</testcase>'
        )
    counts = {
        "tests": len(cases),
        "skipped": sum(outcome == "skipped" for *_, outcome in cases),
        "failures": sum(outcome == "failure" for *_, outcome in cases),
        "errors": sum(outcome == "error" for *_, outcome in cases),
    } | (totals or {})
    attributes = " ".join(f'{key}="{value}"' for key, value in counts.items())
    path = tmp_path / "junit.xml"
    path.write_text(
        '<?xml version="1.0" encoding="utf-8"?><testsuites>'
        f'<testsuite name="pytest" {attributes} time="1.0" timestamp={quoteattr(timestamp)}'
        f' hostname="synthetic">{"".join(body)}</testsuite></testsuites>',
        encoding="utf-8",
    )
    os.utime(path, (modified, modified))
    return path


def gate(tmp_path: Path, path: Path, *, posix: bool = True) -> dict:
    out = tmp_path / "evidence"
    out.mkdir(exist_ok=True)
    arguments = argparse.Namespace(
        name="posix", report=path, out=out, not_before=NOT_BEFORE, require_posix=posix
    )
    try:
        ci_evidence.junit(arguments)
    finally:
        summary = json.loads((out / "summary-posix.json").read_text(encoding="utf-8"))
    return summary


def all_passed() -> list[tuple[str, str, str | None]]:
    return [(CLASSNAME, name, None) for name in REQUIRED]


def test_nine_required_tests_all_passing_satisfy_the_gate(tmp_path: Path) -> None:
    summary = gate(tmp_path, report(tmp_path, all_passed()))
    assert len(REQUIRED) == 9
    assert set(summary["required_posix"].values()) == {"passed"}
    assert summary["integrity_problems"] == []
    copied = (tmp_path / "evidence" / "junit-posix.xml").read_text(encoding="utf-8")
    assert "hostname" not in copied
    assert "timestamp" not in copied


@pytest.mark.parametrize("outcome", ["skipped", "failure", "error"])
def test_a_required_test_that_did_not_pass_fails_the_gate(tmp_path: Path, outcome: str) -> None:
    cases = all_passed()
    cases[3] = (CLASSNAME, cases[3][1], outcome)
    with pytest.raises(ci_evidence.EvidenceError, match="RG-1 release blocker"):
        gate(tmp_path, report(tmp_path, cases))


def test_every_required_test_skipped_fails_the_gate(tmp_path: Path) -> None:
    """What a Windows run, or a POSIX run without the primitives, produces."""
    cases = [(CLASSNAME, name, "skipped") for name in REQUIRED]
    with pytest.raises(ci_evidence.EvidenceError, match="RG-1 release blocker"):
        gate(tmp_path, report(tmp_path, cases))


def test_a_missing_required_test_fails_the_gate(tmp_path: Path) -> None:
    with pytest.raises(ci_evidence.EvidenceError, match="missing"):
        gate(tmp_path, report(tmp_path, all_passed()[1:]))


def test_a_required_test_from_another_module_does_not_count(tmp_path: Path) -> None:
    cases = all_passed()
    cases[0] = ("tests.unit.test_descriptor_access", cases[0][1], None)
    with pytest.raises(ci_evidence.EvidenceError, match="missing"):
        gate(tmp_path, report(tmp_path, cases))


def test_a_duplicated_required_test_fails_the_gate(tmp_path: Path) -> None:
    cases = [*all_passed(), (CLASSNAME, REQUIRED[0], "failure")]
    with pytest.raises(ci_evidence.EvidenceError, match="duplicated"):
        gate(tmp_path, report(tmp_path, cases))


def test_an_unlisted_test_in_the_posix_module_fails_the_gate(tmp_path: Path) -> None:
    cases = [*all_passed(), (CLASSNAME, "test_new_and_unlisted", None)]
    with pytest.raises(ci_evidence.EvidenceError, match="differ"):
        gate(tmp_path, report(tmp_path, cases))


def test_a_report_file_older_than_the_run_fails_the_gate(tmp_path: Path) -> None:
    path = report(tmp_path, all_passed(), modified=NOT_BEFORE - 1)
    with pytest.raises(ci_evidence.EvidenceError, match="not trustworthy"):
        gate(tmp_path, path)


@pytest.mark.parametrize(
    "timestamp",
    [
        datetime.fromtimestamp(NOT_BEFORE - 3600, UTC).isoformat(),  # an earlier run
        "2027-01-15T10:00:00",  # no time zone
        "",
        "not a time",
    ],
)
def test_a_suite_time_stamp_that_is_not_from_this_run_fails_the_gate(
    tmp_path: Path, timestamp: str
) -> None:
    with pytest.raises(ci_evidence.EvidenceError, match="not trustworthy"):
        gate(tmp_path, report(tmp_path, all_passed(), timestamp=timestamp))


@pytest.mark.parametrize("attribute", ["tests", "skipped", "failures", "errors"])
def test_totals_that_disagree_with_the_cases_fail_the_gate(tmp_path: Path, attribute: str) -> None:
    """An edited or truncated report: a failure removed from the cases but still counted."""
    path = report(tmp_path, all_passed(), totals={attribute: 1 if attribute != "tests" else 8})
    with pytest.raises(ci_evidence.EvidenceError, match="not trustworthy"):
        gate(tmp_path, path)


def test_full_suite_report_records_skip_reasons_without_the_posix_requirement(
    tmp_path: Path,
) -> None:
    cases = [("tests.unit.test_x", "test_a", None), ("tests.unit.test_x", "test_b", "skipped")]
    summary = gate(tmp_path, report(tmp_path, cases), posix=False)
    assert summary["totals"] == {"passed": 1, "failure": 0, "error": 0, "skipped": 1}
    assert summary["skip_reasons"] == {"synthetic reason": 1}
    assert "required_posix" not in summary
