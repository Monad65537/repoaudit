"""Line-oriented CI heuristics (SPECIFICATION.md Sections 7.6 and Appendix B).

CI files are not parsed: YAML structure, conditions, anchors and quoting are not
interpreted. A match means that a line *looks like* it runs a command; it is not a semantic
verification of a workflow (Limitation L4).
"""

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from repoaudit.limits import DEFAULT_LIMITS


def _compile(*patterns: str) -> tuple[re.Pattern[str], ...]:
    return tuple(re.compile(pattern, re.IGNORECASE) for pattern in patterns)


TEST_COMMANDS: Final = _compile(
    r"\bpytest\b",
    r"\bpython[0-9.]{0,5} -m (?:pytest|unittest)\b",
    r"\b(?:tox|nox)\b",
    r"\b(?:npm|pnpm|yarn|bun)(?: run)? test\b",
    r"\bgo test\b",
    r"\bcargo (?:test|nextest)\b",
    r"\bmvnw?\b.{0,200}\b(?:test|verify)\b",
    r"\bgradlew?\b.{0,200}\b(?:test|check)\b",
    r"\bdotnet test\b",
    r"\bmake (?:test|check)\b",
    r"\brspec\b",
    r"\bphpunit\b",
    r"\bctest\b",
    r"\bmix test\b",
    r"\bdeno test\b",
    r"\bswift test\b",
    r"\bhatch (?:run )?test\b",
    r"\bjest\b",
    r"\bvitest\b",
)
"""Appendix B.1."""

COVERAGE_MARKERS: Final = _compile(
    r"--cov\b",
    r"\bcoverage (?:run|report|xml|html|json)\b",
    r"\bgo test\b.{0,200}-cover",
    r"\bcargo (?:tarpaulin|llvm-cov)\b",
    r"\b(?:nyc|c8)\b",
    r"--coverage\b",
    r"\bcollectCoverage\b",
    r"\bjacoco\b",
    r"codecov",
    r"coveralls",
)
"""Appendix B.2."""

STATIC_ANALYSIS: Final = _compile(
    r"\bruff\b",
    r"\bflake8\b",
    r"\bpylint\b",
    r"\bmypy\b",
    r"\bpyright\b",
    r"\bblack\b.{0,200}--check",
    r"\bisort\b.{0,200}--check",
    r"\beslint\b",
    r"\bprettier\b.{0,200}--check",
    r"\btsc\b.{0,200}--noEmit",
    r"\bbiome (?:ci|check|lint)\b",
    r"\bgolangci-lint\b",
    r"\bgo vet\b",
    r"\bstaticcheck\b",
    r"\bcargo (?:clippy|fmt)\b",
    r"\brubocop\b",
    r"\bshellcheck\b",
    r"\bhadolint\b",
    r"\bpre-commit\b",
    r"\bactionlint\b",
    r"\b(?:npm|pnpm|yarn|bun)(?: run)? lint\b",
    r"\bmake lint\b",
    r"\bktlint\b",
    r"\bdetekt\b",
    r"\bspotless",
    r"\bcheckstyle\b",
    r"\bdotnet format\b",
    r"\bclang-tidy\b",
    r"\bcppcheck\b",
    r"super-linter",
    r"\bdeno (?:lint|fmt)\b",
    r"\bswiftlint\b",
)
"""Appendix B.3."""

PIPE_TO_SHELL: Final = _compile(
    r"\b(?:curl|wget)\b[^|\n]{0,500}\|\s{0,20}(?:sudo\s{1,20})?(?:ba|z|k|da)?sh\b",
    r"\b(?:curl|wget)\b[^|\n]{0,500}\|\s{0,20}(?:sudo\s{1,20})?python[0-9.]{0,5}\b",
    r"\b(?:iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\b[^|\n]{0,500}\|\s{0,20}"
    r"(?:iex|Invoke-Expression)\b",
    r"\b(?:iex|Invoke-Expression)\b\s{0,20}\(\s{0,20}(?:New-Object\s{1,20}Net\.WebClient|iwr|irm"
    r"|Invoke-WebRequest|Invoke-RestMethod)\b",
)
"""Appendix B.4."""

BUILD_RELEASE: Final = _compile(
    r"\bpython[0-9.]{0,5} -m build\b",
    r"\buv (?:build|publish)\b",
    r"\bpoetry (?:build|publish)\b",
    r"\bhatch (?:build|publish)\b",
    r"\bflit (?:build|publish)\b",
    r"\btwine upload\b",
    r"pypa/gh-action-pypi-publish",
    r"\b(?:npm|pnpm|yarn|bun) publish\b",
    r"\bcargo (?:publish|build --release)\b",
    r"\bgoreleaser\b",
    r"\bdocker (?:build|push)\b",
    r"docker/build-push-action",
    r"softprops/action-gh-release",
    r"\bgh release\b",
    r"actions/upload-artifact",
    r"\bsemantic-release\b",
    r"release-please",
    r"\bmvnw? .{0,200}\b(?:package|deploy)\b",
    r"\bgradlew? .{0,200}\b(?:publish|assemble|build)\b",
    r"\bdotnet (?:pack|publish)\b",
    r"\bcibuildwheel\b",
    r"\bmaturin (?:build|publish)\b",
)
"""Appendix B.5."""

# CI-003. ``uses:`` references are captured case-insensitively (Section 7.6); compliance
# is checked case-sensitively because commit SHAs and digests must be lowercase.
_USES: Final = re.compile(r"uses:", re.IGNORECASE)
_REFERENCE_END: Final = re.compile(r"[\"'\s#]")
_COMMIT_SHA: Final = re.compile(r"[0-9a-f]{40}")
_PINNED_DOCKER: Final = re.compile(r"@sha256:[0-9a-f]{64}\Z")


def text_lines(text: str) -> list[str]:
    """Split on ``\n`` only (like the line counts of Section 5.6), dropping a ``\r`` before
    it. ``str.splitlines`` is not used because it also splits on other separators."""
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return [line.removesuffix("\r") for line in lines]


def is_comment(line: str) -> bool:
    """Section 7.6: a line whose first non-whitespace text is ``#`` or ``//``."""
    stripped = line.lstrip()
    return stripped.startswith(("#", "//"))


def non_comment_lines(text: str) -> Iterator[tuple[int, str]]:
    """Yield ``(1-based line number, line)`` for every non-comment line."""
    for number, line in enumerate(text_lines(text), start=1):
        if not is_comment(line):
            yield number, line


def any_match(text: str, patterns: tuple[re.Pattern[str], ...]) -> bool:
    return any(
        pattern.search(line) is not None
        for _, line in non_comment_lines(text)
        if line.strip()
        for pattern in patterns
    )


def matching_lines(text: str, patterns: tuple[re.Pattern[str], ...]) -> Iterator[int]:
    return (
        number
        for number, line in non_comment_lines(text)
        if line.strip() and any(pattern.search(line) is not None for pattern in patterns)
    )


class ReferenceKind(StrEnum):
    LOCAL = "local"
    DOCKER_DIGEST = "docker_digest"
    PINNED = "pinned"
    UNPINNED = "unpinned"


def classify_reference(reference: str) -> ReferenceKind:
    """Classify a GitHub-Actions-style ``uses:`` reference (CI-003)."""
    if reference.startswith("./"):
        return ReferenceKind.LOCAL
    if reference.startswith("docker://"):
        if _PINNED_DOCKER.search(reference) is not None:
            return ReferenceKind.DOCKER_DIGEST
        return ReferenceKind.UNPINNED
    target, _, sha = reference.partition("@")
    owner, _, repository = target.partition("/")
    repo, subdirectory, path = repository.partition("/")
    if (
        owner
        and repo
        and (not subdirectory or path)
        and "${{" not in reference
        and not any(character.isspace() for character in target)
        and _COMMIT_SHA.fullmatch(sha) is not None
    ):
        return ReferenceKind.PINNED
    return ReferenceKind.UNPINNED


@dataclass(frozen=True, slots=True)
class CiLineFacts:
    """What the line heuristics found in one decoded CI file (line numbers only)."""

    runs_tests: bool
    measures_coverage: bool
    runs_static_analysis: bool
    builds_or_releases: bool
    unpinned_reference_lines: tuple[int, ...]
    pipe_to_shell_lines: tuple[int, ...]
    unpinned_reference_count: int
    pipe_to_shell_count: int


def unpinned_reference_lines(text: str) -> Iterator[int]:
    for number, line in non_comment_lines(text):
        entry = line.lstrip().removeprefix("-").lstrip()
        match = _USES.match(entry)
        if match is None:
            continue
        reference = entry[match.end() :].lstrip()
        if reference.startswith(('"', "'")):
            reference = reference[1:]
        end = _REFERENCE_END.search(reference)
        if end is not None:
            reference = reference[: end.start()]
        if reference and classify_reference(reference) is ReferenceKind.UNPINNED:
            yield number


def _locate_lines(matches: Iterable[int], limit: int) -> tuple[tuple[int, ...], int]:
    lines = []
    count = 0
    for count, line in enumerate(matches, start=1):
        if count <= limit:
            lines.append(line)
    return tuple(lines), count


def ci_line_facts(
    text: str, *, max_findings: int = DEFAULT_LIMITS.max_findings_per_rule
) -> CiLineFacts:
    unpinned, unpinned_count = _locate_lines(unpinned_reference_lines(text), max_findings)
    piped, piped_count = _locate_lines(matching_lines(text, PIPE_TO_SHELL), max_findings)
    return CiLineFacts(
        runs_tests=any_match(text, TEST_COMMANDS),
        measures_coverage=any_match(text, COVERAGE_MARKERS),
        runs_static_analysis=any_match(text, STATIC_ANALYSIS),
        builds_or_releases=any_match(text, BUILD_RELEASE),
        unpinned_reference_lines=unpinned,
        pipe_to_shell_lines=piped,
        unpinned_reference_count=unpinned_count,
        pipe_to_shell_count=piped_count,
    )
