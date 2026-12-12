"""Tests for the immutable domain models (T-MOD-001, T-MOD-002, T-SCO-001)."""

import dataclasses
import itertools

import pytest

from repoaudit.models import (
    Archetype,
    Basis,
    CategoryId,
    CategorySpec,
    Confidence,
    Finding,
    RuleResult,
    RuleSpec,
    Severity,
    SkipReason,
    Status,
)
from repoaudit.paths import RelPath


def make_spec(**overrides: object) -> RuleSpec:
    values: dict[str, object] = {
        "id": "DOC-001",
        "category": CategoryId.DOCUMENTATION,
        "title": "Example rule",
        "weight": 4,
        "archetype": Archetype.PRESENCE,
        "confidence": Confidence.DETERMINISTIC,
        "severity": Severity.MEDIUM,
        "description": "Checks an example property.",
        "evidence": "An example file at the root.",
        "recommendation": "Add an example file.",
        "prerequisite": None,
    }
    values.update(overrides)
    return RuleSpec(**values)  # type: ignore[arg-type]


def make_finding(rule_id: str = "DOC-001", code: str = "DOC-001.missing", **overrides: object):
    values: dict[str, object] = {
        "rule_id": rule_id,
        "code": code,
        "severity": Severity.MEDIUM,
        "confidence": Confidence.DETERMINISTIC,
        "message": "The example file was not found.",
    }
    values.update(overrides)
    return Finding(**values)  # type: ignore[arg-type]


# --- Enumerations -------------------------------------------------------------------------


@pytest.mark.trace("T-MOD-001")
def test_enumeration_values_are_the_specified_literals() -> None:
    assert [member.value for member in Status] == ["pass", "fail", "inconclusive"]
    assert [member.value for member in Severity] == ["info", "low", "medium", "high"]
    assert [member.value for member in Confidence] == ["deterministic", "heuristic"]
    assert [member.value for member in Archetype] == ["presence", "absence", "measurement"]
    assert [member.value for member in CategoryId] == [
        "documentation",
        "structure",
        "testing",
        "ci_cd",
        "security",
        "maintainability",
    ]
    assert [member.value for member in Basis] == [
        "evidence_found",
        "no_violation",
        "within_threshold",
        "evidence_absent",
        "violation_found",
        "no_subject",
        "threshold_not_met",
        "prerequisite_failed",
        "evidence_not_inspectable",
        "prerequisite_inconclusive",
    ]


@pytest.mark.trace("T-MOD-001")
def test_skip_reasons_and_gap_classification() -> None:
    policy = {"link_not_followed", "special_file", "excluded", "oversized_binary"}
    gaps = {
        "offline_file",
        "unsupported_reparse_point",
        "depth_limit",
        "entry_limit",
        "directory_entry_limit",
        "permission_denied",
        "io_error",
        "file_too_large",
        "read_budget_exhausted",
        "changed_during_scan",
        "name_collision",
    }
    assert {reason.value for reason in SkipReason} == policy | gaps
    for reason in SkipReason:
        assert reason.is_gap is (reason.value in gaps)


# --- Immutability -------------------------------------------------------------------------


@pytest.mark.trace("T-MOD-001")
def test_models_are_frozen_and_slotted() -> None:
    spec = make_spec()
    finding = make_finding()
    category = CategorySpec(CategoryId.DOCUMENTATION, "Documentation", 20, 1, "DOC")
    result = RuleResult(spec, Status.PASS, Basis.EVIDENCE_FOUND, 4, "Found.")
    for instance, attribute in (
        (spec, "weight"),
        (finding, "line"),
        (category, "max_points"),
        (result, "points"),
    ):
        with pytest.raises(dataclasses.FrozenInstanceError):
            setattr(instance, attribute, 1)
        assert not hasattr(instance, "__dict__")


# --- CategorySpec -------------------------------------------------------------------------


@pytest.mark.trace("T-MOD-001")
@pytest.mark.parametrize(
    ("arguments", "error"),
    [
        (("documentation", "Documentation", 20, 1, "DOC"), TypeError),
        ((CategoryId.DOCUMENTATION, "", 20, 1, "DOC"), ValueError),
        ((CategoryId.DOCUMENTATION, "Documentation", 0, 1, "DOC"), ValueError),
        ((CategoryId.DOCUMENTATION, "Documentation", True, 1, "DOC"), TypeError),
        ((CategoryId.DOCUMENTATION, "Documentation", 20.0, 1, "DOC"), TypeError),
        ((CategoryId.DOCUMENTATION, "Documentation", 20, 0, "DOC"), ValueError),
        ((CategoryId.DOCUMENTATION, "Documentation", 20, 1, "doc"), ValueError),
        ((CategoryId.DOCUMENTATION, "Documentation", 20, 1, "DOCS"), ValueError),
    ],
)
def test_category_spec_rejects_invalid_values(arguments: tuple, error: type) -> None:
    with pytest.raises(error):
        CategorySpec(*arguments)


# --- RuleSpec -----------------------------------------------------------------------------


@pytest.mark.trace("T-MOD-001")
@pytest.mark.parametrize(
    ("overrides", "error"),
    [
        ({"id": "DOC-1"}, ValueError),
        ({"id": "doc-001"}, ValueError),
        ({"id": "XYZ-001"}, ValueError),
        ({"id": "DOC-0001"}, ValueError),
        ({"id": " DOC-001"}, ValueError),
        ({"id": 1}, TypeError),
        ({"category": "documentation"}, TypeError),
        ({"title": ""}, ValueError),
        ({"title": " Leading space"}, ValueError),
        ({"title": "Line\nbreak"}, ValueError),
        ({"title": "Non-ASCII é"}, ValueError),
        ({"title": "x" * 81}, ValueError),
        ({"weight": 0}, ValueError),
        ({"weight": -1}, ValueError),
        ({"weight": True}, TypeError),
        ({"weight": 4.0}, TypeError),
        ({"weight": "4"}, TypeError),
        ({"archetype": "presence"}, TypeError),
        ({"confidence": "heuristic"}, TypeError),
        ({"severity": "high"}, TypeError),
        ({"description": ""}, ValueError),
        ({"evidence": "\tTabbed"}, ValueError),
        ({"recommendation": "x" * 401}, ValueError),
        ({"prerequisite": "DOC-001"}, ValueError),
        ({"prerequisite": "DOC-01"}, ValueError),
        ({"prerequisite": ""}, ValueError),
    ],
)
def test_rule_spec_rejects_invalid_values(overrides: dict, error: type) -> None:
    with pytest.raises(error):
        make_spec(**overrides)


@pytest.mark.trace("T-MOD-001")
def test_rule_spec_accepts_boundary_values() -> None:
    spec = make_spec(title="x" * 80, weight=1, prerequisite="DOC-002", id="DOC-003")
    assert spec.title == "x" * 80
    assert spec.weight == 1
    assert spec.prerequisite == "DOC-002"


# --- Finding ------------------------------------------------------------------------------


@pytest.mark.trace("T-MOD-001")
@pytest.mark.parametrize(
    ("overrides", "error"),
    [
        ({"code": "DOC-002.missing"}, ValueError),
        ({"code": "DOC-001"}, ValueError),
        ({"code": "DOC-001."}, ValueError),
        ({"code": "DOC-001.Missing"}, ValueError),
        ({"code": "DOC-001.missing_file"}, ValueError),
        ({"code": "DOC-001.-missing"}, ValueError),
        ({"rule_id": "DOC-1"}, ValueError),
        ({"severity": "high"}, TypeError),
        ({"confidence": "heuristic"}, TypeError),
        ({"message": ""}, ValueError),
        ({"message": "two\nlines"}, ValueError),
        ({"path": "README.md"}, TypeError),
        ({"path": RelPath(("README.md",)), "line": 0}, ValueError),
        ({"path": RelPath(("README.md",)), "line": True}, TypeError),
        ({"line": 3}, ValueError),
    ],
)
def test_finding_rejects_invalid_values(overrides: dict, error: type) -> None:
    with pytest.raises(error):
        make_finding(**overrides)


@pytest.mark.trace("T-MOD-001")
def test_finding_accepts_located_and_unlocated_observations() -> None:
    located = make_finding(code="DOC-001.too-short", path=RelPath(("README.md",)), line=1)
    assert located.path == RelPath(("README.md",))
    assert located.line == 1
    assert make_finding().path is None


# --- RuleResult: status and basis matrix --------------------------------------------------

_ALLOWED = {
    # Independent restatement of SPECIFICATION.md Section 6.2.
    (Archetype.PRESENCE, Status.PASS): {Basis.EVIDENCE_FOUND},
    (Archetype.PRESENCE, Status.FAIL): {Basis.EVIDENCE_ABSENT, Basis.PREREQUISITE_FAILED},
    (Archetype.ABSENCE, Status.PASS): {Basis.NO_VIOLATION},
    (Archetype.ABSENCE, Status.FAIL): {
        Basis.VIOLATION_FOUND,
        Basis.NO_SUBJECT,
        Basis.PREREQUISITE_FAILED,
    },
    (Archetype.MEASUREMENT, Status.PASS): {Basis.WITHIN_THRESHOLD},
    (Archetype.MEASUREMENT, Status.FAIL): {
        Basis.THRESHOLD_NOT_MET,
        Basis.NO_SUBJECT,
        Basis.PREREQUISITE_FAILED,
    },
}
for _archetype in Archetype:
    _ALLOWED[(_archetype, Status.INCONCLUSIVE)] = {
        Basis.EVIDENCE_NOT_INSPECTABLE,
        Basis.PREREQUISITE_INCONCLUSIVE,
    }

_PREFIX = {
    Archetype.PRESENCE: ("DOC-002", CategoryId.DOCUMENTATION),
    Archetype.ABSENCE: ("SEC-002", CategoryId.SECURITY),
    Archetype.MEASUREMENT: ("TST-002", CategoryId.TESTING),
}
_FINDING_SUFFIX = {Basis.PREREQUISITE_FAILED: "prerequisite", Basis.NO_SUBJECT: "no-subject"}


def _well_formed_result(spec: RuleSpec, status: Status, basis: Basis) -> RuleResult:
    """Build a result whose only possible defect is the status/basis combination."""
    suffix = _FINDING_SUFFIX.get(basis, "observed")
    findings = (make_finding(spec.id, f"{spec.id}.{suffix}"),) if status is Status.FAIL else ()
    if basis is Basis.PREREQUISITE_INCONCLUSIVE:
        reasons = ("prerequisite_inconclusive",) if status is Status.INCONCLUSIVE else ()
    else:
        reasons = ("permission_denied",) if status is Status.INCONCLUSIVE else ()
    points = spec.weight if status is Status.PASS else 0
    return RuleResult(spec, status, basis, points, "Summary.", (), findings, reasons)


@pytest.mark.trace("T-MOD-002", "T-SCO-001")
@pytest.mark.parametrize("archetype", list(Archetype))
@pytest.mark.parametrize("has_prerequisite", [True, False])
def test_status_basis_matrix(archetype: Archetype, has_prerequisite: bool) -> None:
    rule_id, category = _PREFIX[archetype]
    spec = make_spec(
        id=rule_id,
        category=category,
        archetype=archetype,
        prerequisite=f"{rule_id[:4]}001" if has_prerequisite else None,
    )
    for status, basis in itertools.product(Status, Basis):
        allowed = basis in _ALLOWED[(archetype, status)]
        if basis in {Basis.PREREQUISITE_FAILED, Basis.PREREQUISITE_INCONCLUSIVE}:
            allowed = allowed and has_prerequisite
        if allowed:
            result = _well_formed_result(spec, status, basis)
            assert result.points == (4 if status is Status.PASS else 0)
            assert result.max_points == 4
        else:
            with pytest.raises(ValueError, match=r"basis|prerequisite"):
                _well_formed_result(spec, status, basis)


@pytest.mark.trace("T-SCO-001", "T-MOD-002")
@pytest.mark.parametrize(
    ("status", "basis", "points"),
    [
        (Status.PASS, Basis.EVIDENCE_FOUND, 0),
        (Status.PASS, Basis.EVIDENCE_FOUND, 3),
        (Status.PASS, Basis.EVIDENCE_FOUND, 5),
        (Status.FAIL, Basis.EVIDENCE_ABSENT, 4),
        (Status.INCONCLUSIVE, Basis.EVIDENCE_NOT_INSPECTABLE, 4),
    ],
)
def test_points_must_equal_weight_for_pass_and_zero_otherwise(
    status: Status, basis: Basis, points: int
) -> None:
    spec = make_spec()
    findings = (make_finding(),) if status is Status.FAIL else ()
    reasons = ("io_error",) if status is Status.INCONCLUSIVE else ()
    with pytest.raises(ValueError, match="points"):
        RuleResult(spec, status, basis, points, "Summary.", (), findings, reasons)


@pytest.mark.trace("T-MOD-002")
def test_points_reject_non_integer_types() -> None:
    with pytest.raises(TypeError):
        RuleResult(make_spec(), Status.PASS, Basis.EVIDENCE_FOUND, 4.0, "Summary.")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        RuleResult(make_spec(weight=1), Status.PASS, Basis.EVIDENCE_FOUND, True, "Summary.")


@pytest.mark.trace("T-MOD-002")
def test_findings_and_reasons_must_match_the_status() -> None:
    spec = make_spec()
    finding = make_finding()
    with pytest.raises(ValueError, match="at least one finding"):
        RuleResult(spec, Status.FAIL, Basis.EVIDENCE_ABSENT, 0, "Missing.")
    with pytest.raises(ValueError, match="must not have findings"):
        RuleResult(spec, Status.PASS, Basis.EVIDENCE_FOUND, 4, "Found.", (), (finding,))
    with pytest.raises(ValueError, match="must not have findings"):
        RuleResult(
            spec, Status.INCONCLUSIVE, Basis.EVIDENCE_NOT_INSPECTABLE, 0, "Unknown.", (),
            (finding,), ("io_error",),
        )  # fmt: skip
    with pytest.raises(ValueError, match="at least one reason"):
        RuleResult(spec, Status.INCONCLUSIVE, Basis.EVIDENCE_NOT_INSPECTABLE, 0, "Unknown.")
    with pytest.raises(ValueError, match="must not have reasons"):
        RuleResult(spec, Status.PASS, Basis.EVIDENCE_FOUND, 4, "Found.", (), (), ("io_error",))
    with pytest.raises(ValueError, match="snake_case"):
        RuleResult(
            spec, Status.INCONCLUSIVE, Basis.EVIDENCE_NOT_INSPECTABLE, 0, "Unknown.", (), (),
            ("Permission Denied",),
        )  # fmt: skip


@pytest.mark.trace("T-MOD-002")
def test_findings_must_belong_to_the_rule() -> None:
    foreign = make_finding("DOC-002", "DOC-002.missing")
    with pytest.raises(ValueError, match="belong"):
        RuleResult(make_spec(), Status.FAIL, Basis.EVIDENCE_ABSENT, 0, "Missing.", (), (foreign,))


@pytest.mark.trace("T-MOD-002")
def test_prerequisite_and_no_subject_bases_require_their_finding_codes() -> None:
    dependent = make_spec(id="DOC-002", prerequisite="DOC-001")
    with pytest.raises(ValueError, match=r"DOC-002\.prerequisite"):
        RuleResult(
            dependent, Status.FAIL, Basis.PREREQUISITE_FAILED, 0, "Prerequisite not met.", (),
            (make_finding("DOC-002", "DOC-002.missing"),),
        )  # fmt: skip
    absence = make_spec(id="SEC-002", category=CategoryId.SECURITY, archetype=Archetype.ABSENCE)
    with pytest.raises(ValueError, match=r"SEC-002\.no-subject"):
        RuleResult(
            absence, Status.FAIL, Basis.NO_SUBJECT, 0, "Nothing to verify.", (),
            (make_finding("SEC-002", "SEC-002.potential-secret"),),
        )  # fmt: skip


@pytest.mark.trace("T-MOD-002")
def test_rule_result_rejects_invalid_field_types() -> None:
    spec = make_spec()
    with pytest.raises(TypeError):
        RuleResult(spec, "pass", Basis.EVIDENCE_FOUND, 4, "Found.")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        RuleResult(spec, Status.PASS, "evidence_found", 4, "Found.")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        RuleResult(spec, Status.PASS, Basis.EVIDENCE_FOUND, 4, "Found.", ["README.md"])  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="summary"):
        RuleResult(spec, Status.PASS, Basis.EVIDENCE_FOUND, 4, " ")
    with pytest.raises(ValueError, match="evidence"):
        RuleResult(spec, Status.PASS, Basis.EVIDENCE_FOUND, 4, "Found.", ("bad\x1bitem",))
