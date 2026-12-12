"""Stable error codes, exit codes and exception types (SPECIFICATION.md Sections 8.2, 8.4)."""

from enum import IntEnum, StrEnum


class ExitCode(IntEnum):
    """Process exit codes of the ``repoaudit`` command."""

    SUCCESS = 0
    THRESHOLD_NOT_MET = 1
    ERROR = 2


class ErrorCode(StrEnum):
    """Stable operational error codes. A code is never renamed or reused."""

    INVALID_ARGUMENT = "invalid_argument"
    INVALID_THRESHOLD = "invalid_threshold"
    PATH_NOT_FOUND = "path_not_found"
    PATH_NOT_DIRECTORY = "path_not_directory"
    PATH_NOT_ACCESSIBLE = "path_not_accessible"
    OUTPUT_INSIDE_ROOT = "output_inside_root"
    OUTPUT_IS_DIRECTORY = "output_is_directory"
    OUTPUT_PARENT_MISSING = "output_parent_missing"
    OUTPUT_NOT_ACCESSIBLE = "output_not_accessible"
    OUTPUT_WRITE_FAILED = "output_write_failed"
    NOT_IMPLEMENTED = "not_implemented"
    UNSUPPORTED_PLATFORM = "unsupported_platform"
    INTERRUPTED = "interrupted"
    INTERNAL_ERROR = "internal_error"


class RepoAuditError(Exception):
    """Base class for expected errors that terminate a run with exit code 2."""

    exit_code: ExitCode = ExitCode.ERROR

    def __init__(self, code: ErrorCode, message: str) -> None:
        if not isinstance(code, ErrorCode):
            raise TypeError("code must be an ErrorCode")
        if not isinstance(message, str) or not message.strip():
            raise ValueError("message must be a non-empty string")
        super().__init__(message)
        self.code = code
        self.message = message

    def __str__(self) -> str:
        return f"{self.code}: {self.message}"


class InputError(RepoAuditError):
    """The user supplied invalid input (arguments, paths or thresholds)."""


class OperationalError(RepoAuditError):
    """The run could not be carried out (inaccessible paths, unavailable operations)."""
