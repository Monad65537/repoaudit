"""The immutable audit context that rules evaluate (SPECIFICATION.md Sections 4.1 and 6.7).

The context is built once from the inventory and the analysis. Every fact is computed
eagerly here; rules only look facts up and never touch the file system. Dependencies:

- ``coverage``: the inventory only (listing, kinds, names, sizes, gaps).
- ``texts``: retained content of the files of ``facts.names.needs_content`` (read, decoded).
- ``configs``: ``texts`` of root ``pyproject.toml``, ``setup.cfg``, ``tox.ini`` and
  ``package.json`` (parsed).
- ``ci_files``: CI candidates from ``coverage`` and their ``texts`` (line heuristics).
- ``test_files`` and ``source_files``: names of regular files from ``coverage``.
- ``scan_complete``: the inventory's gaps and the analysis's read gaps.

Decoded text lives only inside this object for the duration of the audit; report-facing
results never contain it.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from repoaudit.analysis import Analysis
from repoaudit.facts import names
from repoaudit.facts.ci import CiLineFacts, ci_line_facts
from repoaudit.facts.coverage import Candidates, Coverage, NamePredicate
from repoaudit.facts.manifests import (
    ConfigFacts,
    ParseFormat,
    parse_ini,
    parse_package_json,
    parse_toml,
    unavailable,
)
from repoaudit.limits import ScanLimits
from repoaudit.models import (
    Diagnostic,
    Entry,
    Inventory,
    Issue,
    SkipReason,
    ordered_issues,
)
from repoaudit.paths import RelPath, name_key

ROOT: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Evidence:
    """Affirmative evidence of a presence rule and the issues that prevent confirming
    absence (SPECIFICATION.md Section 6.2)."""

    found: tuple[RelPath, ...] = ()
    issues: tuple[Issue, ...] = ()

    def __add__(self, other: "Evidence") -> "Evidence":
        return Evidence(
            tuple(sorted({*self.found, *other.found})),
            ordered_issues((*self.issues, *other.issues)),
        )

    @classmethod
    def combine(cls, parts: Iterable["Evidence"]) -> "Evidence":
        result = cls()
        for part in parts:
            result = result + part
        return result


@dataclass(frozen=True, slots=True)
class CiFile:
    """A regular CI file: its line facts if its text is available, otherwise the issue."""

    path: RelPath
    size: int
    facts: CiLineFacts | None
    issue: Issue | None


@dataclass(frozen=True, slots=True)
class AuditContext:
    inventory: Inventory
    analysis: Analysis = field(repr=False)
    limits: ScanLimits = field(repr=False)
    coverage: Coverage = field(repr=False)
    texts: Mapping[RelPath, str] = field(repr=False)
    configs: tuple[ConfigFacts, ...]
    ci_candidates: Candidates
    ci_files: tuple[CiFile, ...]
    test_files: tuple[RelPath, ...] = field(repr=False)
    source_files: tuple[RelPath, ...] = field(repr=False)
    diagnostics: tuple[Diagnostic, ...]
    scan_complete: bool
    incomplete_reasons: tuple[SkipReason, ...]

    # -- text ------------------------------------------------------------------------------

    def text(self, path: RelPath) -> tuple[str | None, Issue | None]:
        """Decoded text of a retained file, or the issue that makes it unavailable."""
        text = self.texts.get(path)
        if text is not None:
            return text, None
        item = self.analysis.file(path)
        if item is None:
            raise KeyError(path)  # only analyzed files are asked for; a defect otherwise
        issue = item.text_issue
        if issue is None:
            raise KeyError(path)  # text available but not retained: a defect
        return None, issue

    # -- candidates ------------------------------------------------------------------------

    def candidates(self, location: tuple[str, ...], predicate: NamePredicate) -> Candidates:
        return self.coverage.candidates(location, predicate)

    def root_candidates(self, predicate: NamePredicate) -> Candidates:
        return self.coverage.candidates(ROOT, predicate)

    def existing(
        self,
        locations: Iterable[tuple[str, ...]],
        predicate: NamePredicate,
        *,
        non_empty: bool = False,
    ) -> Evidence:
        """Presence evidence of regular files (optionally with size > 0) by name."""
        parts = []
        for location in locations:
            found = self.candidates(location, predicate)
            files = tuple(
                entry.path for entry in found.files if not non_empty or (entry.size or 0) > 0
            )
            parts.append(Evidence(files, found.issues))
        return Evidence.combine(parts)

    def config(self, key: str) -> tuple[ConfigFacts, ...]:
        """Parsed facts of root configuration files with name key ``key``."""
        return tuple(item for item in self.configs if name_key(item.path.name) == key)

    def config_evidence(self, key: str, predicate: Callable[[ConfigFacts], bool]) -> Evidence:
        """Evidence from a parsed root configuration file; malformed or unavailable files
        and link candidates contribute issues."""
        candidate_issues = self.root_candidates(lambda name: name_key(name) == key).issues
        found = []
        issues = list(candidate_issues)
        for item in self.config(key):
            if item.issue is not None:
                issues.append(item.issue)
            elif predicate(item):
                found.append(item.path)
        return Evidence(tuple(found), ordered_issues(issues))

    def ci_evidence(self, predicate: Callable[[CiLineFacts], bool]) -> Evidence:
        """Presence evidence from CI line heuristics; unavailable CI files and uninspected
        CI locations contribute issues."""
        found = []
        issues = list(self.ci_candidates.issues)
        for item in self.ci_files:
            if item.facts is None:
                issues.append(item.issue)  # type: ignore[arg-type]
            elif predicate(item.facts):
                found.append(item.path)
        return Evidence(tuple(found), ordered_issues(issues))


_CONFIG_PARSERS = {
    names.PYPROJECT: (ParseFormat.TOML, parse_toml),
    names.SETUP_CFG: (ParseFormat.INI, parse_ini),
    names.TOX_INI: (ParseFormat.INI, parse_ini),
    names.PACKAGE_JSON: (ParseFormat.JSON, parse_package_json),
}


def _decode_texts(analysis: Analysis) -> dict[RelPath, str]:
    texts = {}
    for item in analysis.files:
        if item.content is not None and item.text_issue is None:
            texts[item.path] = item.content.text()
    return texts


def _configs(
    coverage: Coverage, analysis: Analysis, texts: Mapping[RelPath, str]
) -> tuple[ConfigFacts, ...]:
    configs = []
    for key, (parse_format, parser) in _CONFIG_PARSERS.items():
        found = coverage.candidates(ROOT, lambda name, key=key: name_key(name) == key)
        for entry in found.files:
            text = texts.get(entry.path)
            if text is None:
                item = analysis.file(entry.path)
                issue = item.text_issue if item is not None else None
                if issue is None:  # pragma: no cover - retained by needs_content
                    raise RuntimeError("configuration text was not retained")
                configs.append(unavailable(entry.path, parse_format, issue))
            else:
                configs.append(parser(entry.path, text))
    return tuple(sorted(configs, key=lambda item: item.path))


def _ci(
    coverage: Coverage, analysis: Analysis, texts: Mapping[RelPath, str], limits: ScanLimits
) -> tuple[Candidates, tuple[CiFile, ...]]:
    candidates = Candidates()
    for location, patterns in names.CI_LOCATIONS:
        candidates = candidates + coverage.candidates(
            location, lambda name, patterns=patterns: names.matches_patterns(name, patterns)
        )
    files = []
    for entry in candidates.files:
        item = analysis.file(entry.path)
        if item is None:  # pragma: no cover - every regular file is analyzed
            raise RuntimeError("a CI file was not analyzed")
        text = texts.get(entry.path)
        if text is None:
            if item.text_issue is None:
                raise RuntimeError("CI text was not retained")
            files.append(CiFile(entry.path, entry.size or 0, None, item.text_issue))
        else:
            facts = ci_line_facts(text, max_findings=limits.max_findings_per_rule)
            files.append(CiFile(entry.path, entry.size or 0, facts, None))
    return candidates, tuple(files)


def _sources(files: Iterable[Entry]) -> tuple[tuple[RelPath, ...], tuple[RelPath, ...]]:
    tests, sources = [], []
    for entry in files:
        if names.is_test(entry.path):
            tests.append(entry.path)
        elif names.is_source(entry.path):
            sources.append(entry.path)
    return tuple(tests), tuple(sources)


def build_context(inventory: Inventory, analysis: Analysis, limits: ScanLimits) -> AuditContext:
    """Compute every fact once and freeze the result."""
    coverage = Coverage.of(inventory)
    texts = _decode_texts(analysis)
    configs = _configs(coverage, analysis, texts)
    ci_candidates, ci_files = _ci(coverage, analysis, texts, limits)
    test_files, source_files = _sources(coverage.regular_files())
    diagnostics = sorted(
        [*analysis.diagnostics, *(d for item in configs if (d := item.diagnostic) is not None)],
        key=lambda d: (d.path, d.code),
    )
    read_reasons = {skip.reason for skip in analysis.read_skips if skip.reason.is_gap}
    gap_reasons = set(inventory.incomplete_reasons) | read_reasons
    return AuditContext(
        inventory=inventory,
        analysis=analysis,
        limits=limits,
        coverage=coverage,
        texts=MappingProxyType(texts),
        configs=configs,
        ci_candidates=ci_candidates,
        ci_files=ci_files,
        test_files=test_files,
        source_files=source_files,
        diagnostics=tuple(diagnostics),
        scan_complete=not gap_reasons,
        incomplete_reasons=tuple(reason for reason in SkipReason if reason in gap_reasons),
    )
