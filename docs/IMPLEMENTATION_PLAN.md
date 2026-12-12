# RepoAudit Implementation Plan

| Field | Value |
|---|---|
| Target version | 0.1.0 |
| Baseline | `SPECIFICATION.md` (change record through Appendix D.7) |
| Status | Phase 6 implemented: all phases complete. Phases 0-4, 5A, 5B.1, 5B.2, 5C and 6A accepted; Phase 6B published 0.1.0 on 2026-12-12 as the GitHub pre-release `v0.1.0` (commit `36ebfaf`). RG-1 and RG-2 verified for commit `f422ae8` (workflow run 48995572010) and for the released commit (workflow run 49022470347), Spec 11.4; RG-3 retained. |

Each phase ends with a report to the maintainer and requires explicit approval before the
next phase starts. A phase is complete when its exit criteria are met and the locked
environment, pytest, Ruff lint and format checks, and dependency check pass.

---

## 1. Phase Overview

| Phase | Name | Main deliverables |
|---|---|---|
| 0 | Specification and architecture | `SPECIFICATION.md`, `AGENTS.md`, this plan, traceability matrix |
| 1 | Project foundation | Packaging, models, limits, paths, rule catalog metadata, CLI argument contract |
| 2 | Safe scanning and reading | Scanner, exclusions, safe reader, scan and read models, file-system test helpers |
| 3 | Content analysis, rules, engine and scoring | Read scheduling, secret detector, manifest parsing, facts, 34 rule evaluators, prerequisite engine, scoring |
| 4 | Reporting and CLI integration | JSON, text, Markdown renderers, JSON Schema, full CLI, output writing |
| 5 | Acceptance, portability and release readiness | Release-wide acceptance and determinism, POSIX hardening, cross-platform verification, packaging tests, project CI, user documentation |
| 6 | Publication (requires approval) | 6A: candidate CI run; 6B: public repository, private vulnerability reporting, tag `v0.1.0`, GitHub pre-release. No package index upload |

---

## 2. Phase 1 - Project Foundation

### Scope

1. Specification reconciliation (recorded in `SPECIFICATION.md` Appendix D).
2. Repository hygiene files: `.gitignore`, `.gitattributes` (`* text=auto eol=lf`, so
   golden report files keep LF endings under `core.autocrlf=true`), `.editorconfig`,
   `LICENSE` (MIT, "Copyright (c) 2026 Monad"), `README.md` (development status, no
   unimplemented features advertised), `CHANGELOG.md` (Unreleased section),
   `CONTRIBUTING.md`, `SECURITY.md` (no invented contact channels), `.python-version`.
3. `pyproject.toml`: PEP 621 metadata, `version` read dynamically from
   `repoaudit.__version__`, `requires-python = ">=3.12"`, `dependencies = []`,
   `license = "MIT"`, `[project.scripts] repoaudit = "repoaudit.cli:main"`, build backend
   `setuptools>=77`, `[dependency-groups] dev` with pytest and Ruff, Ruff and pytest
   configuration. Generate `uv.lock`; the environment is a project-local `.venv` created
   from the existing Python 3.12 interpreter.
4. Foundation modules under `src/repoaudit/`: `__init__.py` (version), `__main__.py`,
   `constants.py`, `errors.py` (error and exit codes), `limits.py`, `models.py` (enums,
   `CategorySpec`, `RuleSpec`, `Finding`, `RuleResult`, `SkipReason`), `paths.py`
   (`RelPath`, display escaping, name keys, root and output validation), `threshold.py`.
5. Rule catalog metadata: `rules/catalog.py` with all 6 categories and 34 `RuleSpec`
   entries exactly as in `SPECIFICATION.md` Section 7, plus a validator that is run at
   import time. Evaluators are not implemented in this phase.
6. `cli.py`: argument parser with `--version`, `--help`, `scan PATH`, `--format`,
   `--output`, `--fail-under`; validation of the threshold, target path and output path
   (Spec 5.1, 6.5, 8.3); stable error codes (Spec 8.4). After successful validation,
   `scan` exits with code 2 and error code `not_implemented` (Spec 8.6). This behavior is
   replaced in Phase 4.
7. Tests for the Phase 1 scope (Section 8, Phase column `1`). Test helpers for synthetic
   repositories, file-system capability probes and synthetic secrets are created in
   Phase 2, where they are first needed.

### Exit criteria

- `uv sync --locked`, `uv run pytest -q`, `uv run ruff check .`,
  `uv run ruff format --check .` and `uv pip check` succeed on the reference Windows
  environment.
- All tests whose Phase column is `1` pass.
- `uv run repoaudit --version` prints `repoaudit 0.1.0`; `repoaudit scan` exits with code 2.
- No commits, tags, remotes or releases exist.

---

## 3. Phase 2 - Safe Scanning and Reading

Phase 2 was re-scoped when it started (recorded in `SPECIFICATION.md` Appendix D.2): the
Phase 2 brief excludes secret-pattern evaluation and rule-specific analysis, so
`analysis.py` (priority read scheduling), `secrets.py` and `facts/manifests.py` move to
Phase 3 together with their tests (T-RD-007, T-RD-008, T-SEC-001, T-SEC-002,
T-SEC-004..006). The budget and line-count behavior of the reader itself (T-RD-002,
T-RD-009) stays in Phase 2 and is tested in `unit/test_reader.py`.

### Scope

1. `exclusions.py`: name groups, the .NET `bin`/`obj` condition, `*.egg-info` and the
   `pyvenv.cfg` marker (Spec 5.3).
2. `scanner.py`: breadth-first, sorted, link-safe traversal using `lstat` for every
   entry; five-step classification (Spec 5.2); depth, entry and directory-entry limits
   that bound the work performed (Spec 5.7); directory identity verification before and
   after listing; Windows reparse-point and offline-attribute handling; errno mapping;
   NFC name collisions; immutable `Inventory` with statistics, skips and coverage
   (Spec 5.1, 5.2, 5.7, 5.10).
3. `reader.py`: eligibility and read-once checks, total read budget (Spec 5.5), ancestor
   and file revalidation before opening, safe open flags, descriptor identity checks,
   bounded chunked reads, change detection after reading, binary sniffing, decoding and
   line counting (Spec 5.4, 5.6).
4. Scan and read models in `models.py`: `Entry`, `Skip`, `Exclusion`, `Diagnostic`,
   `ScanStatistics`, `Inventory`, opaque `Content`, `FileRead`, `ReadStatistics`
   (Spec 4.3).
5. Test helpers: `tests/helpers/repo_builder.py` (declarative synthetic repositories and
   snapshots), `tests/helpers/fs_caps.py` (symlink, junction, offline-attribute, FIFO,
   chmod, name and case-sensitivity probes), `tests/helpers/secrets_factory.py`
   (run-time construction of synthetic secrets and sentinels),
   `tests/helpers/fault_injection.py` (narrowly scoped `os.lstat` and `os.scandir`
   interposition for races and missing capabilities).

### Exit criteria

- All tests whose Phase column is `2` pass: T-SCN-001..008, T-SCN-010..016,
  T-LNK-001..007, T-RD-001..006, T-RD-009, T-RD-011..016, T-MOD-003, T-SAF-005..007.
  Platform-dependent tests are skipped only by capability probes with explicit reasons.
- No forbidden imports (T-SAF-004); all Phase 1 tests still pass.
- `repoaudit scan` still exits with code 2 and `not_implemented`.

---

## 4. Phase 3 - Rules, Engine and Scoring

### Scope

1. `analysis.py`: priority read scheduling on top of `FileReader` (Spec 5.5); retained
   text for priority files. `secrets.py`: pattern catalog, allowlist, line-number
   computation, per-file cap, value-free `SecretHit` (Spec 10). `facts/manifests.py`:
   TOML/JSON/INI parsing with malformed handling (Spec 5.8). Moved from Phase 2
   (Appendix D.2).
2. `context.py` and `facts/` (`names.py`, `documents.py`, `ci.py`, `coverage.py`,
   `manifests.py`). Source and test classification uses `facts/names.py`.
3. Rule evaluators for all 34 rules in the six category modules.
4. `engine.py`: catalog-order reporting, memoized prerequisite evaluation, finding caps,
   evidence caps, defect handling (Spec 6.3, 6.6).
5. `scoring.py`: points, category aggregation, inconclusive points, upper bound, invariant
   assertions (Spec 6.4).
6. `audit.py` exposes the internal scanner-to-scoring pipeline and an outcome containing
   report-facing metadata. The CLI continues validating arguments and returning `not_implemented`.
7. Freeze the finding-code list (Spec Appendix C). Validate registrations and exercise every code.

### Exit criteria

- T-RD-007, T-RD-008, T-SEC-001, T-SEC-002 and T-SEC-004..006 pass.
- Every rule has passing tests for each reachable status (T-RUL-*).
- T-SCO-*, T-ENG-* pass.
- T-SAF-001..005 and T-SAF-008 verify the applicable filesystem, execution, network and
  privacy invariants on the internal pipeline. Report-format redaction checks are in Phase 4.
- T-ACC-001..005 verify the independently specified per-rule, per-category and overall
  results, scan state and order through the library API.
- T-CAT-009 and T-DOC-001 verify all Phase 3 finding codes and test traceability.

---

## 5. Phase 4 - Reporting and CLI Integration

### Scope

1. `reporting/serialize.py`, `sanitize.py`, `json_report.py`, `text_report.py`,
   `markdown_report.py` (Spec 9).
2. `docs/report.schema.json` (JSON Schema draft 2020-12) and a dependency-free structural
   validator used by tests.
3. `cli.py` and `report_output.py` deliver a single audit, UTF-8/LF stdout, validated
   external output staging and publication, threshold evaluation and sanitized diagnostics.
   The Phase 3 `not_implemented` stub is replaced by the public scan pipeline (Spec 8).
4. Fifteen golden reports under `tests/reporting/golden/`. Independent assertions verify
   every fixture's rule outcomes, category bounds and completeness in each format.

### Exit criteria

- T-RPT-*, T-CLI-*, T-DET-001 and T-SEC-003 pass. The applicable Phase 3 safety and
  traceability checks also cover the public CLI pipeline.
- Golden files are byte-identical on the reference Windows environment.

---

## 6. Phase 5 - Acceptance, Portability and Release Readiness

### Scope

1. Release-wide acceptance suite (including the Phase 3 fixtures), determinism suite,
   safety suite including the new descriptor-relative implementation,
   cross-platform tests (T-XPL-*), packaging tests (T-PKG-*).
2. Project CI workflow `.github/workflows/ci.yml`: matrix `ubuntu-26.04`,
   `windows-2025`, `macos-26` (the images behind the `-latest` labels at the time of
   writing, named explicitly) x Python `3.12`, `3.13`, `3.14` from uv; steps: locked
   install, environment record, Ruff lint, Ruff format check, `uv pip check`, quality and
   schema tests, full pytest with JUnit, the mandatory real POSIX step (Linux and macOS),
   unsupported-platform refusal, CLI smoke tests in all formats and an evidence artifact.
   All actions pinned to commit SHAs; `permissions: contents: read`. Phase 5B.1 delivered
   the workflow (T-XPL-001, T-XPL-004); Phase 5B.2 ran it. Phase 5C added a single Linux
   build job for the sdist and the wheel (hash-pinned backend) and made every matrix job
   install and test those files (T-PKG-001, T-PKG-002; Spec 11.5).
3. `.github/dependabot.yml` for GitHub Actions and the `uv` lockfile.
4. User documentation: complete `README.md` (installation, usage, exit codes, report
   formats, rule catalog link, limitations), `docs/RULES.md` generated from or checked
   against the catalog, `CHANGELOG.md` entry for 0.1.0.
5. Self-audit: run RepoAudit on its own repository and review the result (T-ACC-006).
6. RG-1. Implement POSIX descriptor-relative traversal and reading from the validated
   root descriptor, with no-follow checks on each component. Verify the path-swap
   regression cases on Linux and macOS (Spec 11.4). Phase 5A implemented this (Spec 5.11)
   with simulated tests T-RG-002 and real POSIX tests T-RG-001; the Linux and macOS runs
   belong to Phase 5B. Phase 5B.1 made every T-RG-001 test mandatory in CI
   (`.github/scripts/ci_evidence.py`).
7. Phase 5B.1. `jsonschema` in the `dev` group only; standard Draft 2020-12 validation of
   the report schema (T-RPT-011).
8. Phase 5B.2 (requires approval). Initial commit, private remote, first CI run, review of
   all nine jobs and their evidence; RG-1 and RG-2 are decided only from that run.
   Completed: run 48995572010 on commit `f422ae8` passed all nine jobs and all 54
   mandatory T-RG-001 executions (Spec 11.4).
9. Phase 5C. Release candidate: deferred test corrections (T-SEC-007, descriptor-count
   probe), packaging metadata review, release build and installation tests (T-PKG-*),
   remaining catalog tests (T-DET-002 to T-DET-004, T-ACC-006, T-ACC-007, T-XPL-002,
   T-XPL-003, T-DOC-003), `.github/dependabot.yml`, `docs/RULES.md`, public documentation and
   `docs/RELEASE_AUDIT.md`. One local commit; pushing it, and so its CI run, needs separate
   approval. Completed: with the Phase 6A classifier commit, commit `36ebfaf` passed
   workflow run 49022470347 and was released as `v0.1.0` (Phase 6B).

### Exit criteria

- RG-1 and RG-2 are mandatory before release. Run the full release matrix on Windows,
  Linux and macOS with Python 3.12, 3.13 and 3.14. Linux and macOS runs must exercise
  the descriptor-relative implementation and real symlink, FIFO and permission-denial
  cases. Inspecting the workflow alone does not satisfy the release gates.
- RG-3. Retain documented Windows residual races and make release claims consistent with
  those limits.
- No commits, tags or releases are created without explicit approval.

---

## 7. Test Architecture

```
tests/
  conftest.py                shared fixtures (builder, capability probes, no-network guard)
  helpers/
    repo_builder.py          declarative synthetic repositories in tmp_path
    secrets_factory.py       run-time assembly of synthetic secrets
    fs_caps.py               symlink/junction/offline/FIFO/chmod/name/case probes
    fault_injection.py       scoped os.lstat/os.scandir interposition for races
    schema_check.py          dependency-free JSON Schema subset validator
  unit/                      paths, limits, catalog, scoring, engine, scanner, reader,
                             analysis, secrets, facts
  rules/                     one module per category
  reporting/                 renderers, sanitization, golden/
  cli/                       arguments, exit codes, output handling
  acceptance/                fixtures with manual scores, determinism, safety
  packaging/                 build and install smoke tests (marker: packaging)
  quality/                   forbidden imports, spec synchronization, metadata
```

Markers: `packaging` (builds and installs; may need a build backend from the local cache),
`posix_only`, `windows_only`, `symlink` (requires symlink privilege). Skips always state
their reason.

---

## 8. Test Catalog

Each planned test case has a stable ID referenced by `docs/REQUIREMENTS_TRACEABILITY.md`.

<!-- test-catalog:begin -->
| Test ID | Module | Description | Phase |
|---|---|---|---|
| T-CAT-001 | unit/test_catalog.py | Rule IDs are unique and match `^(DOC\|STR\|TST\|CI\|SEC\|MNT)-[0-9]{3}$`; prefixes match categories | 1 |
| T-CAT-002 | unit/test_catalog.py | Category weight sums equal 20/15/20/15/20/10 and the total equals exactly 100 | 1 |
| T-CAT-003 | unit/test_catalog.py | Every weight is a positive integer; every rule references a defined category | 1 |
| T-CAT-004 | unit/test_catalog.py | Literal snapshot of all 34 IDs, weights and categories detects accidental changes | 1 |
| T-CAT-005 | unit/test_catalog.py | Prerequisites reference existing rules and form an acyclic graph | 1 |
| T-CAT-006 | quality/test_spec_sync.py | Rule table in SPECIFICATION.md matches the implemented catalog exactly | 1 |
| T-CAT-007 | unit/test_catalog.py | Every rule has non-empty title, description, recommendation, severity, confidence and archetype | 1 |
| T-PTH-001 | unit/test_paths.py | Relative POSIX display paths; root displayed as `.`; no absolute components | 1 |
| T-PTH-002 | unit/test_paths.py | NFC normalization and code-point sort key are platform independent | 1 |
| T-PTH-003 | unit/test_paths.py | Escaping of backslashes, surrogate escapes, control, bidi and zero-width characters | 1 |
| T-PTH-004 | unit/test_paths.py | Case-insensitive recognized-name matching via casefold | 1 |
| T-SCO-001 | unit/test_models.py | Points equal weight for pass and zero for fail and inconclusive (enforced by `RuleResult`) | 1 |
| T-SCO-002 | unit/test_scoring.py | Category scores, total, inconclusive points and upper bound aggregation | 3 |
| T-SCO-003 | unit/test_scoring.py | Exhaustive status combinations per category keep 0 <= score <= upper bound <= 100, integers only | 3 |
| T-SCO-004 | acceptance/test_fixtures.py | I4 reachability: an unrelated coverage gap in an otherwise conforming tree makes only SEC-002 inconclusive and yields a delivered report, never an I4 defect | 5 |
| T-ENG-001 | unit/test_engine.py | Prerequisite fail yields fail with prerequisite finding; inconclusive propagates | 3 |
| T-ENG-002 | unit/test_engine.py | Each rule evaluated exactly once; results in catalog order | 3 |
| T-ENG-003 | unit/test_engine.py | Unexpected exception in a rule aborts the audit (no report) | 3 |
| T-ENG-004 | unit/test_engine.py | Finding and evidence caps produce truncation entries with exact remaining counts | 3 |
| T-ENG-005 | unit/test_engine.py | Presence, absence and measurement archetype semantics including no-subject | 3 |
| T-SCN-001 | unit/test_scanner.py | Traversal order independent of creation order; breadth-first sorted | 2 |
| T-SCN-002 | unit/test_exclusions.py | Every documented excluded directory name is recorded and not traversed, at any depth, case-insensitively | 2 |
| T-SCN-003 | unit/test_exclusions.py | Directory containing `pyvenv.cfg` is excluded; root never excluded | 2 |
| T-SCN-004 | unit/test_exclusions.py | `.git` directory and `.git` file are excluded and never read; `vcs` detection | 2 |
| T-SCN-005 | unit/test_scanner.py | Depth limit records `depth_limit` and marks the traversal incomplete | 2 |
| T-SCN-006 | unit/test_scanner.py | Entry limit stops deterministically and records `entry_limit` | 2 |
| T-SCN-007 | unit/test_scanner.py | Directory with more than `max_directory_entries` entries is skipped deterministically | 2 |
| T-SCN-008 | unit/test_scanner.py | Permission-denied directory listing recorded as gap (simulated on all platforms; real chmod on POSIX when not root) | 2 |
| T-SCN-009 | unit/test_paths.py | Root validation: missing, file, unlistable root raise errors with codes `path_not_found`, `path_not_directory`, `path_not_accessible`; root name never absolute | 1 |
| T-SCN-010 | unit/test_scanner.py | FIFO and other special files recorded and never opened (simulated `S_IFIFO` everywhere; real FIFO where `os.mkfifo` works) | 2 |
| T-SCN-011 | unit/test_scanner.py | Windows offline and recall-on-access attributes prevent opening (real offline attribute where settable; simulated recall attributes on files and directories) | 2 |
| T-SCN-012 | unit/test_scanner.py | Errno symbolic names, never localized messages, in skip details | 2 |
| T-SCN-013 | unit/test_scanner.py | Sibling names with equal NFC form: the first by raw code point is kept, the other is a `name_collision` gap; unusual names are recorded and escaped | 2 |
| T-SCN-014 | unit/test_scanner.py | Entry that vanishes or becomes inaccessible between listing and `lstat` is a gap and marks its parent incomplete | 2 |
| T-SCN-015 | unit/test_scanner.py | Directory or root replaced (by a junction or another directory) before or during listing yields `changed_during_scan`; nothing from the replacement is recorded | 2 |
| T-SCN-016 | unit/test_scanner.py | Entry budget counts every entry pulled from a listing, including rejected and excluded ones; at most `max_entries + 1` entries are examined; excluded contents are never listed | 2 |
| T-LNK-001 | unit/test_links.py | File symlink inside root is recorded and not read (skipped without privilege) | 2 |
| T-LNK-002 | unit/test_links.py | Directory symlink to an external directory is not traversed | 2 |
| T-LNK-003 | unit/test_links.py | Windows junction to an external directory is not traversed (no privilege needed) | 2 |
| T-LNK-004 | unit/test_links.py | Symlink loop terminates without traversal | 2 |
| T-LNK-005 | unit/test_links.py | Generic reparse-point attribute is treated as a link (simulated) | 2 |
| T-LNK-006 | unit/test_reader.py | File swapped after traversal (identity or type change) yields `changed_during_scan` | 2 |
| T-LNK-007 | unit/test_scanner.py | Root given as a link is accepted; links inside it are still not followed | 2 |
| T-LNK-008 | rules/test_documentation.py | Candidate that is a link makes a presence rule inconclusive instead of fail | 3 |
| T-RD-001 | unit/test_reader.py | Files above `max_file_bytes` are not content-read; prefix sniff classifies text vs binary | 2 |
| T-RD-002 | unit/test_reader.py | Total read budget exhaustion is deterministic and recorded for every remaining file | 2 |
| T-RD-003 | unit/test_reader.py | NUL-byte binary detection; UTF-16 BOM files are text | 2 |
| T-RD-004 | unit/test_reader.py | UTF-8, UTF-8 BOM, UTF-16 LE/BE decoding; invalid UTF-8 yields `unsupported_encoding` | 2 |
| T-RD-005 | unit/test_reader.py | Empty files: line count zero, no errors | 2 |
| T-RD-006 | unit/test_reader.py | Read permission error recorded as `permission_denied` gap (simulated and POSIX chmod) | 2 |
| T-RD-007 | unit/test_analysis.py | Priority files are read before others under a tight budget | 3 |
| T-RD-008 | unit/test_manifests.py | Malformed TOML, JSON and INI and deeply nested input produce `malformed_file` diagnostics without content | 3 |
| T-RD-009 | unit/test_reader.py | Line counting identical for LF and CRLF files | 2 |
| T-RD-010 | rules/test_documentation.py | Missing, empty, malformed and undecodable documentation files give the specified statuses | 3 |
| T-RD-011 | unit/test_reader.py | Binary sniff inspects exactly `binary_sniff_bytes` bytes (NUL at the last inspected and first uninspected position) | 2 |
| T-RD-012 | unit/test_reader.py | Growth, truncation, rewrite and descriptor identity change between scan, open and end of read yield `changed_during_scan` and no content | 2 |
| T-RD-013 | unit/test_reader.py | Retained content is opaque in repr, str, exceptions, pickle, copy and JSON, and its total size is bounded by the read budget | 2 |
| T-RD-014 | unit/test_reader.py | Only eligible regular inventory files are read, each at most once; ineligible requests raise without reading | 2 |
| T-RD-015 | unit/test_reader.py | Pre-open revalidation: replaced root or ancestor directory, ancestor junction and newly offline file are refused before opening | 2 |
| T-RD-016 | unit/test_reader.py | Read budget boundaries: refusal before opening, sniff bytes and bytes of rejected reads are charged | 2 |
| T-SEC-001 | unit/test_secrets.py | Each pattern detects a run-time synthesized positive example | 3 |
| T-SEC-002 | unit/test_secrets.py | Near-miss negatives (short, wrong prefix, embedded in identifiers) do not match | 3 |
| T-SEC-003 | acceptance/test_safety.py | Secret values absent from JSON, text and Markdown reports, stderr and exception messages | 4 |
| T-SEC-004 | unit/test_secrets.py | AWS `EXAMPLE` allowlist suppresses documentation placeholders | 3 |
| T-SEC-005 | unit/test_secrets.py | Pathological 2 MiB inputs complete within a generous time bound (linear patterns) | 3 |
| T-SEC-006 | unit/test_secrets.py | Correct 1-based line numbers; per-file hit cap; hits store no value | 3 |
| T-SEC-007 | unit/test_secrets.py | No collected test ID contains secret-shaped text (production patterns and stricter prefixes), so synthetic values never reach JUnit reports or CI output | 5 |
| T-RUL-DOC-001 | rules/test_documentation.py | DOC-001 pass, fail, inconclusive (link), primary README selection | 3 |
| T-RUL-DOC-002 | rules/test_documentation.py | DOC-002 pass at 300, fail at 299 non-whitespace characters; inconclusive on undecodable | 3 |
| T-RUL-DOC-003 | rules/test_documentation.py | DOC-003 heading styles, fenced code exclusion, prerequisite fail | 3 |
| T-RUL-DOC-004 | rules/test_documentation.py | DOC-004 heading keywords, prerequisite fail | 3 |
| T-RUL-DOC-005 | rules/test_documentation.py | DOC-005 name variants, 100-character threshold, inconclusive cases | 3 |
| T-RUL-DOC-006 | rules/test_documentation.py | DOC-006 root and docs/ locations, empty file fails | 3 |
| T-RUL-DOC-007 | rules/test_documentation.py | DOC-007 root, docs/ and .github/ locations | 3 |
| T-RUL-STR-001 | rules/test_structure.py | STR-001 comment-only file fails; pattern line passes | 3 |
| T-RUL-STR-002 | rules/test_structure.py | STR-002 each manifest family; nested manifest does not count | 3 |
| T-RUL-STR-003 | rules/test_structure.py | STR-003 pass and fail | 3 |
| T-RUL-STR-004 | rules/test_structure.py | STR-004 threshold boundary (equal passes, +1 byte fails); no-subject; inconclusive | 3 |
| T-RUL-STR-005 | rules/test_structure.py | STR-005 each violation type; case collision on case-sensitive file systems | 3 |
| T-RUL-STR-006 | rules/test_structure.py | STR-006 boundaries 0, 1, 30, 31; hidden files ignored | 3 |
| T-RUL-TST-001 | rules/test_testing.py | TST-001 each naming and directory convention; inconclusive on incomplete traversal | 3 |
| T-RUL-TST-002 | rules/test_testing.py | TST-002 ratio boundaries (T*10 = S passes, below fails), S = 0 case | 3 |
| T-RUL-TST-003 | rules/test_testing.py | TST-003 config files, pyproject/setup.cfg/package.json variants, npm default script | 3 |
| T-RUL-TST-004 | rules/test_testing.py | TST-004 test commands, comment lines ignored, prerequisite | 3 |
| T-RUL-TST-005 | rules/test_testing.py | TST-005 config files, structured keys and line markers | 3 |
| T-RUL-CI-001 | rules/test_ci_cd.py | CI-001 each provider location; empty file fails | 3 |
| T-RUL-CI-002 | rules/test_ci_cd.py | CI-002 static-analysis patterns | 3 |
| T-RUL-CI-003 | rules/test_ci_cd.py | CI-003 SHA, tag, branch, local, docker digest and expression references | 3 |
| T-RUL-CI-004 | rules/test_ci_cd.py | CI-004 curl, wget and PowerShell pipe-to-shell variants and safe negatives | 3 |
| T-RUL-CI-005 | rules/test_ci_cd.py | CI-005 build/release patterns and release configuration files | 3 |
| T-RUL-SEC-001 | rules/test_security.py | SEC-001 locations and inconclusive link case | 3 |
| T-RUL-SEC-002 | rules/test_security.py | SEC-002 fail with located findings; pass; no-subject; inconclusive on unread text file | 3 |
| T-RUL-SEC-003 | rules/test_security.py | SEC-003 each sensitive pattern; `.env.example` allowed | 3 |
| T-RUL-SEC-004 | rules/test_security.py | SEC-004 each accepted pattern; negation and partial patterns do not count | 3 |
| T-RUL-SEC-005 | rules/test_security.py | SEC-005 Dependabot and Renovate locations | 3 |
| T-RUL-MNT-001 | rules/test_maintainability.py | MNT-001 config files and structured sections | 3 |
| T-RUL-MNT-002 | rules/test_maintainability.py | MNT-002 pass, empty file fails | 3 |
| T-RUL-MNT-003 | rules/test_maintainability.py | MNT-003 config variants; empty .husky directory fails | 3 |
| T-RUL-MNT-004 | rules/test_maintainability.py | MNT-004 lockfiles; pinned and unpinned requirements files | 3 |
| T-RUL-MNT-005 | rules/test_maintainability.py | MNT-005 boundary 1,000 passes and 1,001 fails; inconclusive on unread source | 3 |
| T-RUL-MNT-006 | rules/test_maintainability.py | MNT-006 config files, pyproject tables, typed-language manifests | 3 |
| T-RPT-001 | reporting/test_json.py | JSON output validates against `docs/report.schema.json`; all keys present in specified order | 4 |
| T-RPT-002 | reporting/test_golden.py | JSON golden files byte-identical | 4 |
| T-RPT-003 | reporting/test_golden.py | Text golden files byte-identical | 4 |
| T-RPT-004 | reporting/test_golden.py | Markdown golden files byte-identical | 4 |
| T-RPT-005 | reporting/test_portability.py | No absolute path, root parent, user or host name appears in any format | 4 |
| T-RPT-006 | reporting/test_sanitize.py | Control, ANSI escape, bidi and Markdown-injection names are neutralized in every format | 4 |
| T-RPT-007 | reporting/test_contents.py | Every format contains all required sections, limitations and the disclaimer | 4 |
| T-RPT-008 | reporting/test_contents.py | Finding, recommendation and list ordering and numbering per Spec 9.5 | 4 |
| T-RPT-009 | reporting/test_portability.py | Output is UTF-8, LF only, exactly one final newline, including redirected stdout under Windows code pages | 4 |
| T-RPT-010 | reporting/test_contents.py | Heuristic findings are labeled heuristic; security findings say "potential" and "not verified" | 4 |
| T-RPT-011 | reporting/test_schema_standard.py | Reference `jsonschema` Draft202012Validator, offline: the schema passes the draft 2020-12 meta-schema; golden and public-CLI reports validate; deliberate required, type, enum, const, numeric-bound, pattern, length, item-count, uniqueness, additional-property and conditional violations are rejected by both validators | 5 |
| T-CLI-001 | cli/test_cli.py | `--version` prints `repoaudit 0.1.0`, exit 0 | 1 |
| T-CLI-002 | cli/test_cli.py | `--help` and `scan --help` print usage, exit 0 | 1 |
| T-CLI-003 | cli/test_cli.py | `scan PATH` defaults to text; each `--format` value writes that format to stdout | 4 |
| T-CLI-004 | cli/test_output.py | `--output` writes the file atomically, prints nothing on stdout, replaces an existing file | 4 |
| T-CLI-005 | cli/test_output.py | `--output` inside the scanned root (directly, nested, via `..`, via different letter case on case-insensitive file systems) is rejected with exit 2 and `output_inside_root` before scanning; root unchanged | 1 |
| T-CLI-006 | cli/test_output.py | `--output` to a directory or a missing parent fails with exit 2 (`output_is_directory`, `output_parent_missing`); no file created | 1 |
| T-CLI-007 | cli/test_cli.py | Missing, non-directory and unlistable PATH exit 2 with the corresponding error code | 1 |
| T-CLI-008 | cli/test_cli.py | Missing subcommand, missing PATH, unknown option, invalid format exit 2 | 1 |
| T-CLI-009 | cli/test_cli.py | `--fail-under` rejects nan, inf, -1, 100.1, 1e2, +50, abc and empty values with `invalid_threshold`, and accepts 0, 72.5, 100 | 1 |
| T-CLI-010 | cli/test_exit_codes.py | Threshold boundaries: equal exits 0, threshold above score by 0.5 exits 1, 0 always exits 0, 100 exits 1 unless score is 100 | 4 |
| T-CLI-011 | cli/test_exit_codes.py | Incomplete scan: threshold compares the lower bound; warning on stderr | 4 |
| T-CLI-012 | cli/test_exit_codes.py | Internal error and keyboard interrupt exit 2 without traceback or output file | 4 |
| T-CLI-013 | cli/test_exit_codes.py | Exit 1 still writes the full report; stderr names score and threshold | 4 |
| T-CLI-014 | cli/test_cli.py | Valid `scan` arguments dispatch one audit and one renderer. Complete output is delivered by the CLI and module entry point (replaces the development-stub assertions) | 4 |
| T-CLI-015 | cli/test_output.py | External output validates and revalidates alias and file identities, stages exclusively and handles failures, replacement and hard-link safety without truncating scanned files | 4 |
| T-THR-001 | unit/test_threshold.py | Threshold parsing grammar and comparison boundaries (score equal to threshold passes; 0 always passes; fractional thresholds) | 1 |
| T-MOD-001 | unit/test_models.py | Models are immutable and slotted; invalid field values and types (including `bool` as int) are rejected at construction | 1 |
| T-MOD-002 | unit/test_models.py | `RuleResult` enforces the status/basis matrix, points equal to weight only for pass, prerequisite bases only with a prerequisite, and finding/reason rules per status | 1 |
| T-MOD-003 | unit/test_scan_models.py | Scan and read models enforce kind/metadata, ordering, parent, exclusion, coverage, `vcs` and classification/skip invariants; incomplete scans never report complete; content is opaque | 2 |
| T-LIM-001 | unit/test_limits.py | `ScanLimits` defaults equal the specified literals; invalid and inconsistent limits are rejected | 1 |
| T-ERR-001 | unit/test_errors.py | Error codes and exit codes equal the specified literal values; errors carry their code | 1 |
| T-CAT-008 | unit/test_catalog.py | Catalog order is deterministic (category order, then ID); the validator rejects duplicates, unknown categories, wrong sums, unknown prerequisites, cycles and misordered rules | 1 |
| T-CAT-009 | quality/test_finding_codes.py | Appendix C matches the runtime registry, every active code is emitted, and finding metadata follows the catalog | 3 |
| T-DOC-001 | quality/test_traceability.py | Traceability matrix integrity: every requirement has tests, every referenced test exists, every catalog test is referenced, rule matrix matches the catalog and fixture totals; every catalog test of an implemented phase is linked by a `pytest.mark.trace` marker in its module | 1 |
| T-DOC-002 | quality/test_spec_sync.py | Specification tables for categories, limits, skip reasons, error codes and rule recommendations match the code | 1 |
| T-DOC-003 | quality/test_rules_doc.py | `docs/RULES.md` is exactly the document generated from the rule catalog | 5 |
| T-DET-001 | acceptance/test_determinism.py | Repeated in-process runs produce identical bytes in all formats | 4 |
| T-DET-002 | acceptance/test_determinism.py | Subprocess runs with different PYTHONHASHSEED values produce identical bytes | 5 |
| T-DET-003 | acceptance/test_determinism.py | Different creation order, modification times and parent directories produce identical bytes | 5 |
| T-DET-004 | acceptance/test_determinism.py | Output independent of locale and console encoding environment variables | 5 |
| T-SAF-001 | acceptance/test_safety.py | Scanned tree byte- and metadata-identical (names, sizes, contents, mtimes) before and after an internal audit | 3 |
| T-SAF-002 | acceptance/test_safety.py | No socket creation during an internal audit (socket guard) | 3 |
| T-SAF-003 | acceptance/test_safety.py | Runtime guards for process creation and for static handling of scripts, hooks and configuration during an internal audit | 3 |
| T-SAF-004 | quality/test_forbidden_imports.py | AST scan of `src/` finds no forbidden imports or calls (Spec 11.1) | 1 |
| T-SAF-005 | unit/test_fs_safety.py | The scanner opens no files; only `reader.py` reads content, each file at most once, inside the root | 2 |
| T-SAF-006 | unit/test_fs_safety.py | Sentinel content outside the root, reachable only through junctions or swaps, is never returned | 2 |
| T-SAF-007 | unit/test_fs_safety.py | Scanning and reading leave the scanned tree and link targets unchanged; identical trees give identical results | 2 |
| T-SAF-008 | acceptance/test_safety.py | Audit outcomes and parser diagnostics are free of content secrets and absolute roots. Filename escaping and L16 are verified separately | 3 |
| T-ACC-001 | acceptance/test_fixtures.py | AF-EMPTY scores exactly 0 (manual calculation in Section 9) | 3 |
| T-ACC-002 | acceptance/test_fixtures.py | AF-MINIMAL scores exactly 22 | 3 |
| T-ACC-003 | acceptance/test_fixtures.py | AF-COMPLETE scores exactly 100 | 3 |
| T-ACC-004 | acceptance/test_fixtures.py | AF-MIXED scores exactly 45 with the listed per-rule statuses | 3 |
| T-ACC-005 | acceptance/test_fixtures.py | AF-INCOMPLETE scores 90, inconclusive 10, upper bound 100, scan incomplete | 3 |
| T-ACC-006 | acceptance/test_self_audit.py | Self-audit of the RepoAudit repository completes with no SEC-002 findings | 5 |
| T-ACC-007 | acceptance/test_limits.py | Tight-limit fixture reports each limit reason and stays deterministic | 5 |
| T-XPL-001 | (CI workflow `.github/workflows/ci.yml`) | Full suite on ubuntu, windows and macos with Python 3.12, 3.13 and 3.14; on Linux and macOS every T-RG-001 test must pass (enforced by `.github/scripts/ci_evidence.py`) | 5 |
| T-XPL-002 | acceptance/test_portability.py | POSIX-only names (reserved characters, trailing dot) are flagged on POSIX | 5 |
| T-XPL-003 | acceptance/test_portability.py | CRLF and LF variants of a fixture yield identical rule results | 5 |
| T-XPL-004 | quality/test_workflow.py | CI workflow configuration: 3 x 3 matrix without fail-fast, read-only permissions, no persisted credentials, every action pinned to a full SHA with its release, no expressions in run scripts, locked installs, mandatory POSIX step covering every T-RG-001 test, artifacts limited to the distributions and the evidence, one hash-pinned build job that every matrix job depends on, mandatory installed-distribution tests, no publishing | 5 |
| T-XPL-005 | quality/test_ci_evidence.py | CI evidence gate: a JUnit report passes only if fresh (written and started after the recorded run start) and internally consistent; with the POSIX requirement every T-RG-001 test must appear exactly once and pass, and an unlisted, missing, skipped, failed or duplicated test fails the gate | 5 |
| T-RG-001 | acceptance/test_posix_access.py | Descriptor-relative traversal and reads keep access beneath the validated root in POSIX ancestor replacement regressions | 5 |
| T-RG-002 | unit/test_descriptor_access.py | Simulated descriptor-relative primitives: mode equivalence, identity and no-follow refusals, root replacement, listing races, descriptor-open failures, descriptor cleanup on errors and a bound of four open descriptors | 5 |
| T-PKG-001 | packaging/test_package.py | Release sdist and wheel (built by the CI build job or the release procedure, supplied in `REPOAUDIT_DIST_DIR`): names, metadata version 0.1.0, license MIT, requires-python >=3.12, no runtime dependencies, wheel contains only `repoaudit` with `py.typed`, entry point and RECORD hashes, sdist contains only build inputs, no secret match or build-machine path | 5 |
| T-PKG-002 | packaging/test_package.py | Wheel installed into a fresh virtual environment without development tools: import resolves outside the checkout, metadata, `pip check`, `repoaudit` and `python -m repoaudit` version and help, all three formats, exit codes 0, 1 and 2, `--output` | 5 |
| T-QA-001 | (CI and local) | `ruff check .` and `ruff format --check .` report no issues | 1 |
| T-QA-002 | quality/test_metadata.py | `pyproject.toml` declares no runtime dependencies and requires Python >=3.12 | 1 |
| T-QA-003 | quality/test_metadata.py | `repoaudit.__version__` equals `0.1.0` and matches installed metadata | 1 |
<!-- test-catalog:end -->

---

## 9. Acceptance Fixtures and Manually Calculated Scores

Fixtures are built in `tmp_path` by `tests/helpers/repo_builder.py`. Expected scores are
literal values calculated by hand from the rule definitions below; tests MUST NOT derive
them from the catalog.

### AF-EMPTY

An empty directory. Every rule fails. Presence rules lack qualifying candidates, absence
rules and STR-006 have empty subject sets, and TST-002 requires at least one test. A rule
with a failed prerequisite inherits the prerequisite failure.

**Expected: score 0, inconclusive 0, upper bound 0, scan complete.**

### AF-MINIMAL

A single file `README.md` with content `# Demo\n`.

| Rule | Status | Points | Reason |
|---|---|---|---|
| DOC-001 | pass | 4 | README.md at root |
| DOC-002..DOC-004 | fail | 0 | 5 non-whitespace characters. The heading matches neither predicate. |
| DOC-005..DOC-007 | fail | 0 | missing |
| STR-001..STR-003 | fail | 0 | missing |
| STR-004 | pass | 2 | one file, below 10 MiB |
| STR-005 | pass | 2 | one portable name |
| STR-006 | pass | 2 | one non-hidden root file |
| TST-001..TST-005 | fail | 0 | no tests, no configuration, no CI |
| CI-001..CI-005 | fail | 0 | no CI (prerequisite fails for 002-005) |
| SEC-001 | fail | 0 | missing |
| SEC-002 | pass | 8 | one text file read, no matches |
| SEC-003 | pass | 4 | one file, not sensitive |
| SEC-004 | fail | 0 | prerequisite STR-001 fails |
| SEC-005 | fail | 0 | missing |
| MNT-001..MNT-004 | fail | 0 | missing |
| MNT-005 | fail | 0 | no source files (no-subject) |
| MNT-006 | fail | 0 | missing |

**Expected: 4 + 2 + 2 + 2 + 8 + 4 = 22; inconclusive 0.**

### AF-COMPLETE

| Path | Content summary |
|---|---|
| `README.md` | At least 300 non-whitespace characters; headings `## Installation` and `## Usage` |
| `LICENSE` | Full MIT license text |
| `CHANGELOG.md`, `CONTRIBUTING.md`, `SECURITY.md` | Short non-empty documents |
| `.gitignore` | `__pycache__/`, `.venv/`, `.env` |
| `.gitattributes` | `* text=auto eol=lf` |
| `.editorconfig` | `root = true` and a `[*]` section |
| `.pre-commit-config.yaml` | One Ruff hook entry |
| `pyproject.toml` | `[project]`, `[tool.pytest.ini_options]`, `[tool.coverage.run]`, `[tool.ruff]`, `[tool.mypy]` |
| `uv.lock` | Non-empty lockfile text |
| `src/demo/__init__.py`, `src/demo/core.py` | Short modules |
| `tests/test_core.py` | One test |
| `.github/workflows/ci.yml` | `uses:` steps pinned to 40-hex SHAs; runs `ruff check .`, `pytest --cov`, `python -m build` |
| `.github/dependabot.yml` | Non-empty configuration |

Root non-hidden files: 7 (README.md, LICENSE, CHANGELOG.md, CONTRIBUTING.md, SECURITY.md,
pyproject.toml, uv.lock). Test files T = 1, non-test source files S = 2, 1 x 10 >= 2.
Every rule passes.

**Expected: 20 + 15 + 20 + 15 + 20 + 10 = 100; inconclusive 0.**

### AF-MIXED

| Path | Content summary |
|---|---|
| `README.md` | At least 300 non-whitespace characters; heading `## Installation`; no usage-type heading |
| `CHANGELOG.md` | Non-empty |
| `.gitignore` | `__pycache__/` only |
| `.env` | `DEBUG=1` |
| `pyproject.toml` | `[project]` and `[tool.ruff]` only |
| `src/app/*.py` | 10 modules; `src/app/big.py` has 1,200 lines |
| `config/settings.py` | Contains a synthetic AWS access key ID assembled at test time |
| `tests/test_main.py` | One test |
| `.github/workflows/ci.yml` | `uses: actions/checkout@v4`; runs `ruff check .`, `pytest`, `curl -sSL https://example.invalid/install.sh \| bash` |

| Rule | Status | Points | Reason |
|---|---|---|---|
| DOC-001 | pass | 4 | README.md |
| DOC-002 | pass | 2 | >= 300 characters |
| DOC-003 | pass | 3 | Installation heading |
| DOC-004 | fail | 0 | no usage heading |
| DOC-005 | fail | 0 | no license |
| DOC-006 | pass | 2 | CHANGELOG.md |
| DOC-007 | fail | 0 | no contributing guide |
| STR-001 | pass | 3 | one pattern |
| STR-002 | pass | 4 | pyproject.toml |
| STR-003 | fail | 0 | no .gitattributes |
| STR-004 | pass | 2 | no large files |
| STR-005 | pass | 2 | portable names |
| STR-006 | pass | 2 | 3 non-hidden root files |
| TST-001 | pass | 6 | tests/test_main.py |
| TST-002 | fail | 0 | T = 1, S = 11, 1 x 10 < 11 |
| TST-003 | fail | 0 | no runner configuration |
| TST-004 | pass | 4 | `pytest` in CI |
| TST-005 | fail | 0 | no coverage configuration |
| CI-001 | pass | 5 | workflow present |
| CI-002 | pass | 3 | `ruff check` |
| CI-003 | fail | 0 | `actions/checkout@v4` unpinned |
| CI-004 | fail | 0 | curl piped to bash |
| CI-005 | fail | 0 | no build or release step |
| SEC-001 | fail | 0 | no security policy |
| SEC-002 | fail | 0 | synthetic AWS key in config/settings.py |
| SEC-003 | fail | 0 | `.env` present |
| SEC-004 | fail | 0 | .gitignore lacks an environment pattern |
| SEC-005 | fail | 0 | no update automation |
| MNT-001 | pass | 3 | `[tool.ruff]` |
| MNT-002..MNT-004 | fail | 0 | missing |
| MNT-005 | fail | 0 | big.py has 1,200 lines |
| MNT-006 | fail | 0 | no type checker configuration |

**Expected: documentation 11 + structure 13 + testing 10 + CI/CD 8 + security 0 +
maintainability 3 = 45; inconclusive 0.**

### AF-INCOMPLETE

AF-COMPLETE plus `src/demo/extra.py`, whose read fails with a permission error (simulated
on all platforms by patching the reader's open function; additionally with `chmod 000` on
POSIX when not running as root).

- SEC-002: no secrets found, but an in-scope file was not read -> inconclusive (8).
- MNT-005: no long files found, but a source file was not read -> inconclusive (2).
- TST-002: T = 1, S = 3, 1 x 10 >= 3 -> pass. All other rules pass as in AF-COMPLETE.

**Expected: score 90, inconclusive 10, upper bound 100, `scan.complete = false`,
`incomplete_reasons = ["permission_denied"]`. With `--fail-under 90` exit 0; with
`--fail-under 90.5` exit 1.**

---

## 10. Risks and Mitigations

| Risk | Mitigation |
|---|---|
| Symbolic-link tests cannot run on the reference Windows machine (no privilege) | Capability probe and explicit skips; junction tests cover Windows; CI covers Linux and macOS symlinks |
| `core.autocrlf=true` in the reference environment alters golden files | `.gitattributes` with `eol=lf`; golden comparison on bytes; T-XPL-003 |
| Console code page cp1250 corrupts non-ASCII output | Reconfigure stdout to UTF-8 and LF (Spec 8.3); T-RPT-009 |
| Localized OS error messages (Polish locale) break determinism | Errno symbolic names only (Spec 5.4); T-SCN-012 |
| Fake secrets in tests trigger push protection or self-audit findings | Run-time assembly of secrets; T-ACC-006 |
| Build backend download needed for packaging tests | `packaging` marker; tests skip with reason when the backend is unavailable offline; CI runs them |
| Heuristic false positives reduce trust | Confidence labels, documented limitations, conservative pattern set |
| Rule catalog drift between specification and code | T-CAT-004, T-CAT-006 |
| Slow regex matching or excessive finding retention on adversarial content | Review fixed-width prefixes and repeated character classes, bound retained locations, and exercise dense matches and repeated near misses in T-SEC-005 |
| Very large repositories | Fixed limits that bound the work performed; incompleteness reported, never hidden; T-SCN-016 |
| Concurrent modification and parent-directory swaps during an audit | `lstat` classification, directory identity checks, descriptor identity checks and `O_NOFOLLOW` where available. See Spec L9 and L14. POSIX uses descriptor-relative access (Spec 5.11, implemented in Phase 5A); verified on Linux and macOS under RG-1 and RG-2 (Spec 11.4). |
| POSIX code paths (`O_NOFOLLOW`, FIFOs, chmod) cannot be exercised on the reference Windows machine | Capability-probed tests skip with reasons; the Phase 5B CI workflow runs them on Linux and macOS and fails if any T-RG-001 test skips |
