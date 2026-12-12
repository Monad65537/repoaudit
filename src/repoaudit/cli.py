"""Command-line interface (SPECIFICATION.md Section 8)."""

import argparse
import errno
import sys
from collections.abc import Sequence
from typing import Any, NoReturn, TextIO

from repoaudit import __version__
from repoaudit.audit import run_audit
from repoaudit.constants import DEFAULT_OUTPUT_FORMAT, TOOL_NAME, OutputFormat
from repoaudit.errors import ErrorCode, ExitCode, OperationalError, RepoAuditError
from repoaudit.paths import errno_name, validate_output_path, validate_root
from repoaudit.report_output import write_report
from repoaudit.reporting import render_report
from repoaudit.reporting.serialize import build_report
from repoaudit.threshold import display_threshold, parse_threshold

_DESCRIPTION = "Deterministic, offline repository hygiene auditing."


class _ArgumentParser(argparse.ArgumentParser):
    """Argument parser that reports syntax errors with a stable error code."""

    def error(self, message: str) -> NoReturn:
        _write_stderr(self.format_usage())
        _report_error(ErrorCode.INVALID_ARGUMENT, "invalid command-line arguments (see --help)")
        self.exit(ExitCode.ERROR)


def _parser_options() -> dict[str, Any]:
    options: dict[str, Any] = {"allow_abbrev": False}
    if sys.version_info >= (3, 14):
        options["color"] = False  # Python 3.14 colors help output by default.
    return options


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the ``repoaudit`` command."""
    parser = _ArgumentParser(prog=TOOL_NAME, description=_DESCRIPTION, **_parser_options())
    parser.add_argument("--version", action="version", version=f"{TOOL_NAME} {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="{scan}", required=True)
    scan = commands.add_parser(
        "scan",
        help="audit a directory",
        description="Audit the directory PATH and report its repository hygiene score.",
        **_parser_options(),
    )
    scan.add_argument("path", metavar="PATH", help="directory to audit")
    scan.add_argument(
        "--format",
        choices=[output_format.value for output_format in OutputFormat],
        default=DEFAULT_OUTPUT_FORMAT.value,
        help="report format (default: %(default)s)",
    )
    scan.add_argument(
        "--output",
        metavar="FILE",
        help="write the report to FILE, which must be outside PATH (default: standard output)",
    )
    scan.add_argument(
        "--fail-under",
        metavar="SCORE",
        dest="fail_under",
        help="exit with code 1 if the score is below SCORE, a number from 0 to 100",
    )
    return parser


def _write_stream(stream: TextIO, data: bytes, encoding: str) -> None:
    buffer = getattr(stream, "buffer", None)
    if buffer is None:
        # Redirects such as StringIO expose a character stream without encoding or newline rules.
        text = data.decode(encoding)
        if stream.write(text) != len(text):
            raise OSError(errno.EIO, "short stream write")
        stream.flush()
        return
    # Avoid buffering a failed pipe write for an implicit retry during interpreter shutdown.
    destination = getattr(buffer, "raw", buffer)
    pending = memoryview(data)
    while pending:
        written = destination.write(pending)
        if not written:
            raise OSError(errno.EIO, "short stream write")
        pending = pending[written:]
    destination.flush()


def _write_stderr(text: str) -> None:
    if sys.stderr is None:
        return
    encoding = getattr(sys.stderr, "encoding", None) or "utf-8"
    try:
        _write_stream(sys.stderr, text.encode(encoding, "backslashreplace"), encoding)
    except (OSError, ValueError):
        # An unavailable diagnostic stream cannot provide another diagnostic.
        return


def _report_error(code: ErrorCode, message: str) -> None:
    _write_stderr(f"{TOOL_NAME}: error: {code}: {message}\n")


def _write_stdout(payload: bytes) -> None:
    try:
        if sys.stdout is None:
            raise OSError(errno.EBADF, "stdout is not available")
        _write_stream(sys.stdout, payload, "utf-8")
    except OSError as error:
        raise OperationalError(
            ErrorCode.OUTPUT_WRITE_FAILED, f"could not write the report ({errno_name(error)})"
        ) from None
    except UnicodeError:
        raise OperationalError(
            ErrorCode.OUTPUT_WRITE_FAILED, "could not encode the report"
        ) from None
    except ValueError:
        raise OperationalError(
            ErrorCode.OUTPUT_WRITE_FAILED, "the report output stream is closed"
        ) from None


def _run_scan(arguments: argparse.Namespace) -> int:
    threshold = parse_threshold(arguments.fail_under) if arguments.fail_under is not None else None
    root = validate_root(arguments.path)
    output = validate_output_path(arguments.output, root) if arguments.output is not None else None
    outcome = run_audit(root)
    report = build_report(outcome, threshold)
    rendered = render_report(report, OutputFormat(arguments.format))
    try:
        payload = rendered.encode("utf-8")
    except UnicodeError:
        raise OperationalError(
            ErrorCode.OUTPUT_WRITE_FAILED, "could not encode the report"
        ) from None
    if output is None:
        _write_stdout(payload)
    else:
        write_report(payload, output, root)

    if not outcome.scan_complete:
        reasons = ", ".join(reason.value for reason in outcome.incomplete_reasons)
        _write_stderr(
            f"{TOOL_NAME}: warning: scan incomplete ({reasons}); score is a lower bound\n"
        )
    if threshold is not None and report["summary"]["threshold_met"] is False:
        _write_stderr(
            f"{TOOL_NAME}: score {outcome.scores.score} is below threshold "
            f"{display_threshold(threshold)}\n"
        )
        return ExitCode.THRESHOLD_NOT_MET
    return ExitCode.SUCCESS


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return the process exit code."""
    try:
        parser = build_parser()
        arguments = parser.parse_args(argv)
        if arguments.command == "scan":
            return _run_scan(arguments)
        parser.error(f"unknown command {arguments.command!r}")
    except SystemExit as exit_request:  # raised by argparse for --help, --version and errors
        code = exit_request.code
        return code if isinstance(code, int) else ExitCode.ERROR
    except RepoAuditError as error:
        _report_error(error.code, error.message)
        return error.exit_code
    except KeyboardInterrupt:
        _report_error(ErrorCode.INTERRUPTED, "the run was interrupted")
        return ExitCode.ERROR
    except Exception as error:  # noqa: BLE001 - defects must not print a traceback
        _report_error(
            ErrorCode.INTERNAL_ERROR,
            f"unexpected {type(error).__name__}; please report this as a bug",
        )
        return ExitCode.ERROR
