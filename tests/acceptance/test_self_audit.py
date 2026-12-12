"""Self-audit of the RepoAudit repository (T-ACC-006). Real: audits this checkout read-only.

The score itself is not asserted, because it depends on which optional tooling files the
checkout contains; the release audit records it (docs/RELEASE_AUDIT.md). The test checks the
properties that must hold for any clean checkout: the scan completes, no potential secret
is found (every synthetic secret in the test suite is assembled at run time) and the
reports are deterministic.
"""

import pytest

from helpers.audit_helpers import audit, result
from helpers.doc_tables import REPO_ROOT
from repoaudit.constants import OutputFormat
from repoaudit.reporting import render_report
from repoaudit.reporting.serialize import build_report

pytestmark = pytest.mark.trace("T-ACC-006")


def test_self_audit_finds_no_secret_and_completes() -> None:
    outcome = audit(REPO_ROOT)
    secrets = result(outcome, "SEC-002")
    assert (secrets.status.value, secrets.basis.value) == ("pass", "no_violation")
    assert secrets.findings == ()
    assert outcome.scan_complete is True
    assert outcome.incomplete_reasons == ()


def test_self_audit_reports_are_deterministic() -> None:
    first, second = audit(REPO_ROOT), audit(REPO_ROOT)
    for output_format in OutputFormat:
        assert render_report(build_report(first, None), output_format) == render_report(
            build_report(second, None), output_format
        )
