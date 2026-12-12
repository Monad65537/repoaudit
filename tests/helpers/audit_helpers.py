"""Run the internal audit pipeline on synthetic repositories, with optional fault injection.

Faults are simulated with the narrowly scoped wrappers of ``fault_injection``: a fake
``lstat`` result turns an entry into a link or an offline file, a failing ``scandir``
leaves a directory unlisted, and a failing ``os.open`` leaves a file unread. The root is
validated before any wrapper is installed.
"""

import errno
import os
import stat
from collections.abc import Iterable
from pathlib import Path

import pytest

from helpers.fault_injection import (
    LstatPatch,
    ScandirPatch,
    fake_status,
    force_path_mode,
    raising,
    same_path,
)
from repoaudit.audit import AuditOutcome, run_audit
from repoaudit.limits import ScanLimits
from repoaudit.models import RuleResult
from repoaudit.paths import ScanRoot, validate_root

FILE_ATTRIBUTE_OFFLINE = 0x1000
LINK_MODE = stat.S_IFLNK | 0o777


def denied() -> PermissionError:
    return PermissionError(errno.EACCES, "simulated")


def prepare_audit(
    root: Path,
    monkeypatch: pytest.MonkeyPatch | None = None,
    *,
    links: Iterable[str] = (),
    offline: Iterable[str] = (),
    unlisted: Iterable[str] = (),
    unknown: Iterable[str] = (),
    unread: Iterable[str] = (),
) -> ScanRoot:
    """Validate the root and install path-specific simulated faults."""
    scan_root = validate_root(str(root))
    faults = [*links, *offline, *unlisted, *unknown, *unread]
    if faults and monkeypatch is None:
        raise ValueError("fault injection requires monkeypatch")
    if faults and monkeypatch is not None:
        force_path_mode(monkeypatch)
        lstat_patch = LstatPatch()
        for name in links:
            lstat_patch.on(root / name, lambda s: fake_status(s, st_mode=LINK_MODE))
        for name in offline:
            lstat_patch.on(
                root / name,
                lambda s: fake_status(
                    s, st_file_attributes=getattr(s, "st_file_attributes", 0)
                    | FILE_ATTRIBUTE_OFFLINE
                ),
            )  # fmt: skip
        for name in unknown:
            lstat_patch.on(root / name, raising(denied()))
        if links or offline or unknown:
            monkeypatch.setattr(os, "lstat", lstat_patch)
        if unlisted:
            scandir_patch = ScandirPatch()
            for name in unlisted:
                scandir_patch.fail(root / name if name != "." else root, denied())
            monkeypatch.setattr(os, "scandir", scandir_patch)
        if unread:
            real_open = os.open
            targets = [root / name for name in unread]

            def failing_open(path: object, *args: object, **kwargs: object) -> int:
                if any(same_path(path, target) for target in targets):
                    raise denied()
                return real_open(path, *args, **kwargs)  # type: ignore[arg-type]

            monkeypatch.setattr(os, "open", failing_open)
    return scan_root


def audit(
    root: Path,
    monkeypatch: pytest.MonkeyPatch | None = None,
    *,
    limits: ScanLimits | None = None,
    **faults: Iterable[str],
) -> AuditOutcome:
    """Audit ``root``. Relative POSIX paths name the entries to fault (simulated)."""
    return run_audit(prepare_audit(root, monkeypatch, **faults), limits or ScanLimits())


def result(outcome: AuditOutcome, rule_id: str) -> RuleResult:
    matches = [item for item in outcome.results if item.spec.id == rule_id]
    assert len(matches) == 1
    return matches[0]


def verdict(outcome: AuditOutcome, rule_id: str) -> tuple[str, str]:
    item = result(outcome, rule_id)
    return item.status.value, item.basis.value


def reasons(outcome: AuditOutcome, rule_id: str) -> tuple[str, ...]:
    return result(outcome, rule_id).inconclusive_reasons


def codes(outcome: AuditOutcome, rule_id: str) -> list[str]:
    return [finding.code for finding in result(outcome, rule_id).findings]


def located(outcome: AuditOutcome, rule_id: str) -> list[tuple[str, str | None, int | None]]:
    return [
        (f.code, f.path.display() if f.path else None, f.line)
        for f in result(outcome, rule_id).findings
    ]


PASS = ("pass", "evidence_found")
ABSENT = ("fail", "evidence_absent")
NOT_INSPECTABLE = ("inconclusive", "evidence_not_inspectable")
VIOLATION = ("fail", "violation_found")
NO_VIOLATION = ("pass", "no_violation")
NO_SUBJECT = ("fail", "no_subject")
PREREQ_FAILED = ("fail", "prerequisite_failed")
PREREQ_INCONCLUSIVE = ("inconclusive", "prerequisite_inconclusive")
WITHIN = ("pass", "within_threshold")
NOT_MET = ("fail", "threshold_not_met")


def synthetic_audit(
    root: Path,
    links: Iterable[str] = (),
    skips: Iterable[tuple[str, str]] = (),
    *,
    limits: ScanLimits | None = None,
) -> AuditOutcome:
    """Evaluate a synthesized inventory (simulated): ``links`` become link entries in the
    root (names the local file system may reject, such as ``a:b`` or case variants), and
    ``skips`` adds ``(name, reason)`` root skips. Nothing below ``root`` is read."""
    from repoaudit.models import (
        Entry,
        EntryKind,
        Inventory,
        ScanStatistics,
        Skip,
        SkipReason,
    )
    from repoaudit.paths import RelPath

    root.mkdir(parents=True, exist_ok=True)
    entries = tuple(
        sorted(
            (Entry(RelPath((name,)), EntryKind.LINK, name) for name in links),
            key=lambda entry: entry.path,
        )
    )
    skip_items = tuple(
        sorted(
            (Skip(RelPath((name,)), SkipReason(reason)) for name, reason in skips),
            key=lambda skip: skip.sort_key,
        )
    )
    inventory = Inventory(
        root=validate_root(str(root)),
        vcs=None,
        entries=entries,
        excluded=(),
        skips=skip_items,
        incomplete_directories=(RelPath(),) if skip_items else (),
        statistics=ScanStatistics(),
    )
    return run_audit(inventory.root, limits or ScanLimits(), scanner=lambda root, limits: inventory)
