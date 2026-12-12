"""Tests for stable error codes, exit codes and exception types (T-ERR-001)."""

import pytest

from repoaudit.errors import ErrorCode, ExitCode, InputError, OperationalError, RepoAuditError

pytestmark = pytest.mark.trace("T-ERR-001")


def test_exit_codes_equal_the_specified_values() -> None:
    assert [(member.name, int(member)) for member in ExitCode] == [
        ("SUCCESS", 0),
        ("THRESHOLD_NOT_MET", 1),
        ("ERROR", 2),
    ]


def test_error_codes_equal_the_specified_literals_in_order() -> None:
    assert [member.value for member in ErrorCode] == [
        "invalid_argument",
        "invalid_threshold",
        "path_not_found",
        "path_not_directory",
        "path_not_accessible",
        "output_inside_root",
        "output_is_directory",
        "output_parent_missing",
        "output_not_accessible",
        "output_write_failed",
        "not_implemented",
        "unsupported_platform",
        "interrupted",
        "internal_error",
    ]


@pytest.mark.parametrize("error_type", [InputError, OperationalError])
def test_errors_carry_their_code_message_and_exit_code(error_type: type) -> None:
    error = error_type(ErrorCode.PATH_NOT_FOUND, "'missing' does not exist")
    assert isinstance(error, RepoAuditError)
    assert error.code is ErrorCode.PATH_NOT_FOUND
    assert error.message == "'missing' does not exist"
    assert error.exit_code == 2
    assert str(error) == "path_not_found: 'missing' does not exist"


def test_errors_reject_invalid_construction() -> None:
    with pytest.raises(TypeError):
        InputError("path_not_found", "message")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="message"):
        InputError(ErrorCode.PATH_NOT_FOUND, "")
    with pytest.raises(ValueError, match="message"):
        InputError(ErrorCode.PATH_NOT_FOUND, "   ")
