# RepoAudit Specification

| Field | Value |
|---|---|
| Product | RepoAudit |
| Version | 0.1.0 |
| Document status | Released as 0.1.0 (alpha) on 2026-12-12, tag `v0.1.0` (all phases accepted; changes recorded in Appendix D) |
| Report schema version | 1.0 |
| License | MIT |

The key words MUST, MUST NOT, SHOULD, SHOULD NOT and MAY in this document are to be
interpreted as described in RFC 2119.

---

## 1. Purpose and Scope

RepoAudit is a deterministic, offline command-line tool that statically inspects a local
directory (normally a source-code repository), evaluates it against a fixed catalog of
documented repository-hygiene rules, and produces a structured audit report containing a
score, per-category scores, per-rule results, findings, recommendations, scan-completeness
information and limitations.

### 1.1 Goals

- G1. Evaluate repository hygiene through explicit, documented, deterministic rules.
- G2. Produce actionable findings and recommendations.
- G3. Produce byte-identical reports for byte-identical inputs on every supported platform.
- G4. Treat the scanned repository as untrusted input and never alter or execute it.
- G5. Be honest about evidence: distinguish passing, failing and inconclusive results, and
  distinguish heuristic signals from deterministic observations.

### 1.2 Non-goals

- RepoAudit is NOT a vulnerability scanner, a secret-scanning service, a linter, a test
  runner or a code-quality metric.
- RepoAudit does NOT claim comprehensive detection of anything. The secret detector covers
  a small, documented set of patterns only.
- RepoAudit does NOT inspect Git history, the Git index, remote hosting settings (branch
  protection, required reviews, repository secrets) or any network resource.
- RepoAudit does NOT parse YAML (no standard-library parser exists); CI analysis is
  line-oriented and heuristic.
- RepoAudit does NOT provide configuration files, plugins, rule suppression or custom rules
  in version 0.1.0.

### 1.3 Interpretation of the Score

The score is the sum of the weights of the rules that passed. It measures conformance to
the RepoAudit rule catalog and nothing else. Every report MUST state that the score is not
proof of software quality, correctness or security, and that a passing security rule is not
evidence that the repository is free of vulnerabilities or secrets.

- **Maximum score.** A score of 100 means that the repository satisfied every documented,
  partly heuristic criterion of the catalog as observed in the scanned file tree. It does
  not establish objective repository quality, correctness or security, and reports MUST NOT
  describe it in those terms.
- **Lower and upper bound.** `score` counts only rules that passed on affirmative evidence;
  it is a lower bound. `score_upper_bound` adds the weights of inconclusive rules; it is the
  arithmetic ceiling obtained by assigning full weight to every inconclusive rule
  (Section 6.4).
- **Incomplete scans.** When `scan.complete` is false, `score` remains a valid lower bound,
  `score_upper_bound` may exceed it, and a score of 100 is impossible (Section 6.4,
  invariant I4). Thresholds always use the lower bound (Section 6.5).

---

## 2. Technical Constraints

| ID | Constraint |
|---|---|
| TC-1 | Python 3.12 or newer (`requires-python = ">=3.12"`). The release test matrix covers 3.12, 3.13 and 3.14 (Section 11.4). |
| TC-2 | Runtime dependencies: Python standard library only (`dependencies = []`). |
| TC-3 | Development tools: pytest (tests), Ruff (lint and format) and jsonschema (independent Draft 2020-12 validation of the report schema, in tests only), declared in the `dev` dependency group (PEP 735). No other development tool is required, and none is a runtime dependency. |
| TC-4 | Packaging: PEP 621 `pyproject.toml`, `src/` layout, build backend `setuptools>=77` (PEP 639 license expression). Release builds pin the backend by version and hash in `.github/build-constraints.txt` (Section 11.5). |
| TC-5 | License: MIT (`license = "MIT"`, `LICENSE` file at repository root). |
| TC-6 | Platforms: Windows, Linux and macOS. |
| TC-7 | Version: `0.1.0`, defined once in `src/repoaudit/__init__.py` and read by the build backend. |
| TC-8 | Console entry point: `repoaudit = "repoaudit.cli:main"`; module entry point `python -m repoaudit`. |
| TC-9 | Environment and dependency management: uv with a committed `uv.lock`; the development virtual environment is project-local (`.venv/`, not committed). `.python-version` pins the minor version `3.12`. |

---

## 3. Terminology

| Term | Definition |
|---|---|
| Target | The directory named by the `PATH` argument. |
| Root | The target after validation. Root-relative paths are expressed relative to it. |
| Entry | Any directory entry encountered during traversal (file, directory, link, special file, offline entry, non-link reparse point). |
| Regular file | An entry that is a regular file according to `lstat` (not a link, not a reparse point, not a special file). |
| Link | A symbolic link, a Windows junction, or any other Windows name-surrogate reparse point (Section 5.2). |
| Non-link reparse point | A Windows reparse point whose tag is not a name surrogate (for example deduplicated, cloud or app-execution-alias files). Never opened; recorded as a coverage gap. |
| Confirmed absence | Every location where the required evidence could exist was fully inspected and the evidence was not found (basis `evidence_absent`, Section 6.2). |
| Not inspectable | Evidence could exist in a location that could not be inspected (basis `evidence_not_inspectable`). Never treated as absence. |
| Excluded directory | A directory skipped by a documented exclusion rule (Section 5.3). Its contents are out of scope. |
| In-scope text file | A non-excluded regular file that is not classified as binary (Section 5.6). |
| Display path | The canonical, sanitized, root-relative POSIX representation of a path (Section 5.9). |
| Rule | A catalog entry with a stable ID, a fixed weight and a deterministic evaluation procedure. |
| Rule result | The status (`pass`, `fail`, `inconclusive`) and evidence produced by evaluating a rule. |
| Finding | A concrete, located observation attached to a rule result (for example, one secret match). |
| Diagnostic | An observation that does not create a coverage gap but may make individual rules inconclusive (`malformed_file`, `unsupported_encoding`; Section 5.10). |
| Gap | A skip whose completeness effect is *gap* (Section 5.10): evidence could exist there but was not inspected. |
| Subject set | The set of items that an absence rule must examine (Section 6.2). |

---

## 4. Architecture

### 4.1 Pipeline

```
CLI (argparse)
  -> validate arguments and target          [cli.py]
  -> Scanner.scan(root, limits)             [scanner.py, exclusions.py]
       -> Inventory (entries, exclusions, skips, traversal coverage)
  -> FileReader(inventory, limits).read(path)  [reader.py]
       -> FileRead per file (classification, encoding, line count, opaque content)
  -> Analyzer.analyze(inventory, limits)    [analysis.py, secrets.py]  (Phase 3)
       -> FileAnalysis per file (classification, counts, secret hits and opaque retained content)
  -> AuditContext(inventory, analyses)      [context.py, facts/*]
       -> shared immutable facts (CI files, manifests, test files, evidence coverage)
  -> Engine.evaluate(catalog, context)      [engine.py, rules/*]
       -> RuleResult per rule (catalog order; prerequisites memoized)
  -> Scoring.aggregate(results)             [scoring.py]
  -> AuditOutcome                           [audit.py]
  -> Public report data                     [reporting/serialize.py]
  -> Renderer (json | text | markdown)      [reporting/*]
  -> UTF-8, LF bytes -> stdout or atomic file write
```

The CLI validates the scan and optional report paths before invoking the internal audit
once. The scanner lists and checks entry metadata, and the analyzer uses the reader for
content. The report conversion selects documented fields and gives one renderer plain
public data. The CLI sends the encoded result to stdout or the external report writer.

### 4.2 Module Structure

```
src/repoaudit/
  __init__.py            __version__ = "0.1.0"
  __main__.py            python -m repoaudit -> cli.main()
  cli.py                 argument parsing, one audit, one render, stdout and exit codes
  constants.py           tool name, maximum score, report schema version
  errors.py              ErrorCode, ExitCode, InputError, OperationalError (exit code 2)
  limits.py              ScanLimits (frozen dataclass) and documented defaults
  models.py              enums and frozen dataclasses (Section 4.3)
  paths.py               RelPath, NFC normalization, display-path escaping, sort keys,
                         target and output path validation
  threshold.py           --fail-under parsing and threshold comparison
  exclusions.py          directory exclusion groups and the pyvenv.cfg marker
  scanner.py             bounded, link-safe, deterministic traversal -> Inventory; opens no file
  reader.py              FileReader: revalidated, bounded, read-once file reads; read budget;
                         binary, encoding and line-count classification -> FileRead
  secrets.py             secret pattern catalog, matching, allowlist (never stores values)
  analysis.py            priority read scheduling and content analysis -> FileAnalysis (Phase 3)
  context.py             AuditContext: read-only access to inventory, analyses and facts
  audit.py               run_audit: internal scan-to-scoring pipeline and safe outcome
  report_output.py       validation, exclusive staging and atomic external output publication
  facts/
    __init__.py
    names.py             recognized file-name catalogs (Appendix A)
    documents.py         README/LICENSE/... candidate selection, heading extraction
    manifests.py         pyproject.toml, setup.cfg, tox.ini, package.json parsing
    ci.py                CI file discovery and line-oriented heuristics
    coverage.py          location and whole-tree evidence availability
  rules/
    __init__.py
    catalog.py           ordered category and rule metadata, invariant validation
    finding_codes.py     active finding code registry (Appendix C)
    base.py              evaluation helpers (Phase 3)
    documentation.py     DOC-001..DOC-007
    structure.py         STR-001..STR-006
    testing.py           TST-001..TST-005
    ci_cd.py             CI-001..CI-005
    security.py          SEC-001..SEC-005
    maintainability.py   MNT-001..MNT-006
  engine.py              rule evaluation, prerequisite resolution
  scoring.py             points, category and total aggregation
  reporting/
    __init__.py
    sanitize.py          Markdown escaping of canonical display strings
    serialize.py         AuditOutcome -> allowlisted ordered public report data
    json_report.py
    text_report.py
    markdown_report.py
```

The CLI calls `audit.py`, the report conversion and the external writer. Rules use only
`AuditContext` and never access the filesystem. `paths.py` validates paths, `scanner.py`
lists entries and reads metadata, and `reader.py` alone opens scanned input files.
`report_output.py` handles the external destination under Section 8.3. The renderers
operate on public data in memory.

### 4.3 Data Models

Internal domain models use frozen, slotted dataclasses, `enum.StrEnum` and tuples.
Absolute working paths are private to filesystem access. The typed public report is an
ordered mapping of explicitly selected fields. Domain validation rejects invalid rule
results, points and finding associations before conversion into public data.

| Model | Fields (type) |
|---|---|
| `Status` | `pass`, `fail`, `inconclusive` |
| `Severity` | `info`, `low`, `medium`, `high` |
| `Confidence` | `deterministic`, `heuristic` |
| `Archetype` | `presence`, `absence`, `measurement` (Section 6.2) |
| `Basis` | Why a result has its status (Section 6.2): `evidence_found`, `no_violation`, `within_threshold`, `evidence_absent`, `violation_found`, `no_subject`, `threshold_not_met`, `prerequisite_failed`, `evidence_not_inspectable`, `prerequisite_inconclusive` |
| `CategoryId` | `documentation`, `structure`, `testing`, `ci_cd`, `security`, `maintainability` |
| `EntryKind` | `file`, `directory`, `link`, `special`, `offline`, `reparse_point` (Section 5.2) |
| `ExclusionGroup` | `version_control`, `virtual_environment`, `dependencies`, `caches`, `generated_artifacts` (Section 5.3) |
| `SkipReason` | Codes in Section 5.10 |
| `CategorySpec` | `id: CategoryId`, `title: str`, `max_points: int`, `order: int`, `rule_prefix: str` |
| `RuleSpec` | `id: str`, `category: CategoryId`, `title: str`, `weight: int`, `archetype: Archetype`, `confidence: Confidence`, `severity: Severity` (failure severity), `description: str`, `evidence: str` (evidence requirements), `recommendation: str`, `prerequisite: str \| None` |
| `ScanLimits` | Section 5.7 |
| `RelPath` | `parts: tuple[str, ...]` (NFC), `display: str`, `sort_key` |
| `Entry` | `path: RelPath`, `kind: EntryKind`, `raw_name: str` (name as listed, used only to build open paths; its NFC form equals `path.name`), `size: int \| None`, `identity: tuple[int, int] \| None`, `mtime_ns: int \| None`; property `depth`. Files carry size, `lstat` identity and modification time; directories carry identity only; other kinds carry none. `raw_name`, `identity` and `mtime_ns` are omitted from `repr` |
| `Skip` | `path: RelPath`, `reason: SkipReason`, `detail: str \| None` (errno symbolic name matching `[A-Z][A-Z0-9_]{0,31}`, never a localized message) |
| `Exclusion` | `path: RelPath` (never the root), `group: ExclusionGroup` |
| `ScanStatistics` | `entries_examined`, `directories_listed`, `files_seen`, `links_skipped`, `special_files_skipped`, `directories_excluded` (non-negative `int`) |
| `Inventory` | `root: ScanRoot` (its `repr` shows only the root name), `vcs: "git" \| None`, `entries: tuple[Entry, ...]` (strictly sorted, every parent is the root or a directory entry), `excluded: tuple[Exclusion, ...]` (each with exactly one `excluded` skip), `skips: tuple[Skip, ...]` (sorted by path, then reason order of Section 5.10), `incomplete_directories: tuple[RelPath, ...]` (the root or directory-like entries, each with a gap at itself or a direct child), `statistics: ScanStatistics`; derived `complete` (no gap skip), `incomplete_reasons`, `entry(path)`, `readable_files()` |
| `Classification` | `text`, `binary`, `unread` |
| `Encoding` | `utf-8`, `utf-8-sig`, `utf-16`, `unsupported` |
| `DiagnosticCode`, `Diagnostic` | `malformed_file`, `unsupported_encoding`; `Diagnostic(code, path, detail, line)` (line is positive or null) |
| `Content` | Opaque, immutable bytes of a read text file with its `Encoding`; `raw()`, `text()` (strict decode; `ValueError` for `unsupported`). `repr`/`str` show only size and encoding; pickling and copying raise `TypeError` |
| `FileRead` | `path`, `classification`, `bytes_read`, `encoding`, `line_count`, `skip_reason`, `skip_detail`, `content` (excluded from `repr` and equality). `text` requires encoding, line count and content of exactly `bytes_read` bytes and no skip; `binary` has no skip or `oversized_binary`; `unread` has a gap reason (`file_too_large`, `read_budget_exhausted`, `changed_during_scan`, `permission_denied`, `io_error`, `offline_file`) and no text attributes; a `read_budget_exhausted` refusal has `bytes_read = 0` |
| `ReadStatistics` | `files_read`, `bytes_read`, `binary_files` |
| `FileAnalysis` | `path`, `classification`, `bytes_read`, `encoding`, `line_count`, `skip_reason`, `skip_detail`, `secret_hits`, `secret_hit_total`, optional opaque `content` on paths needed for content rules |
| `SecretHit` | `pattern_id: str`, `line: int` (never the matched value) |
| `Finding` | `rule_id: str`, `code: str`, `severity: Severity`, `confidence: Confidence`, `message: str`, `path: RelPath \| None`, `line: int \| None` |
| `RuleResult` | `spec: RuleSpec`, `status: Status`, `basis: Basis`, `points: int`, `summary: str`, `evidence: tuple[str, ...]`, `findings: tuple[Finding, ...]`, `inconclusive_reasons: tuple[str, ...]` |
| `ErrorCode` | Stable operational error codes (Section 8.4) |
| `ExitCode` | `0` success, `1` threshold not met, `2` error |
| `CategoryResult` | `spec: CategorySpec`, `score: int`, `inconclusive_points: int`, rule counts |
| `AuditOutcome` | Rule results and scores, scan completeness and reasons, diagnostics, escaped target name, VCS, limits, scan and read statistics, exclusions and skips |
| `Report` | `schema_version`, tool, target, summary, scan, categories, rules, findings, recommendations, limitations, disclaimer (Section 9) |

---

## 5. Scan Model

### 5.1 Target Validation

1. `PATH` MUST exist and MUST be a directory; otherwise exit code 2.
2. `PATH` MAY itself be a symbolic link or junction to a directory: the user named it
   explicitly. It is resolved once with `os.path.realpath(PATH, strict=True)`. No link
   encountered *inside* the root is ever followed.
3. The root directory MUST be listable; otherwise exit code 2 (nothing can be audited).
   Listability is checked by opening and immediately closing an `os.scandir` iterator; no
   entry is examined during validation.
4. Error codes: `path_not_found` (missing), `path_not_directory`, `path_not_accessible`
   (any other `OSError`, including permission errors).
5. The report identifies the target only by `root_name` (`ScanRoot.name`: the final
   component of the resolved root, or `.` when none exists, e.g. a drive root). Absolute
   paths MUST NOT appear in any report. Validation also records the root's `lstat`
   identity, against which the root is re-verified before each listing and read.
6. `vcs` is `"git"` if an entry named `.git` (file or directory) exists at the root,
   otherwise `null`. Its contents are never read.

### 5.2 Traversal

- Traversal is breadth-first. Child directories are appended to the queue in the sort-key
  order of Section 5.9. Breadth-first order guarantees that root-level evidence is
  collected before any traversal limit is reached.
- **Listing.** Before a directory is listed, `os.lstat` of its path MUST show a directory
  (not a link or reparse point) with the identity recorded when it was discovered;
  otherwise it is recorded as `changed_during_scan` (or the mapped `OSError` reason) and
  not listed. The listing collects names from `os.scandir` with a bounded cap
  (Section 5.7). After the listing, the identity check is repeated; a directory replaced
  while it was listed contributes no entries. In the descriptor-relative access mode
  (Section 5.11) the directory is instead opened component by component from the root
  descriptor, each component's identity is checked with `os.fstat`, the names are listed
  from that descriptor, and after the listing the directory is reached again from the root
  descriptor; a directory moved or replaced while it was listed contributes no entries.
- **All-or-nothing listings.** A listing that fails (any `OSError`, including one raised
  in the middle of the iteration) or that exceeds a limit contributes no entries at all.
  Therefore the result never depends on the order in which the operating system returns
  names, and a partial listing is never presented as a complete directory.
- **Metadata.** For every listed name, metadata is read with `os.lstat` (path-based mode)
  or `os.stat(name, dir_fd=directory, follow_symlinks=False)` (descriptor-relative mode),
  never by following links. `DirEntry` metadata is not used for identity: on Windows
  `DirEntry.stat()` reports `st_ino` and `st_dev` as 0 (verified in the Phase 1
  environment). `DirEntry.is_symlink() or DirEntry.is_junction()` is used only as an
  additional link signal. An `lstat` error for one name (the entry vanished, became
  inaccessible or failed) is a gap at that name (Section 5.10), and the parent directory
  is marked incomplete.
- **Classification** of `lstat` metadata, in this order:
  1. The link signal above, or `stat.S_ISLNK` -> `link`.
  2. Windows only: `st_file_attributes` has `FILE_ATTRIBUTE_REPARSE_POINT` (0x400) and
     `st_reparse_tag` is a name surrogate (bit `0x20000000` set; this includes
     `IO_REPARSE_TAG_SYMLINK` 0xA000000C and `IO_REPARSE_TAG_MOUNT_POINT` 0xA0000003) ->
     `link`.
  3. Windows only: attributes include `FILE_ATTRIBUTE_OFFLINE` (0x1000),
     `FILE_ATTRIBUTE_RECALL_ON_OPEN` (0x40000) or `FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS`
     (0x400000) -> `offline`, recorded with reason `offline_file`, never opened or listed
     (opening could trigger a cloud download, i.e. network access). The constants are
     defined by RepoAudit because the `stat` module does not provide the two recall
     attributes.
  4. Windows only: any other reparse point (non-name-surrogate tag, for example
     deduplication, cloud-file or app-execution-alias tags) -> `reparse_point`, recorded
     with reason `unsupported_reparse_point`, never opened or traversed. Unlike links,
     these entries hold in-tree content that RepoAudit cannot read safely, so they are a
     coverage gap.
  5. `stat.S_ISDIR` -> `directory`; `stat.S_ISREG` -> `file`; anything else -> `special`.
- The link checks MUST precede the directory check: on Windows,
  `DirEntry.is_dir(follow_symlinks=False)` returns `True` for junctions (verified in the
  Phase 0 environment).
- An `offline` or `reparse_point` entry whose mode is a directory is also added to
  `incomplete_directories`, because its subtree is uninspected.
- Identity `(st_dev, st_ino)` is recorded for files and directories; files also record
  `st_size` and `st_mtime_ns`, which the reader uses to detect changes (Section 5.4).
- Links and special files are recorded in the inventory and in `skips` (reasons
  `link_not_followed`, `special_file`). They are never opened, read or traversed. The
  scanner never opens any file, so a FIFO or device can never block the scan.
- **Names.** Names are NFC-normalized (Section 5.9). If two siblings have the same NFC
  form (possible on file systems that do not normalize, for example U+00E9 and the
  sequence U+0065 U+0301), the name first in raw code-point order is recorded and every
  other one is recorded as a `name_collision` gap; the parent is marked incomplete. The
  original (raw) name is kept in `Entry.raw_name` and used to build paths for later
  file-system access.
- Depth: the root has depth 0; an entry directly in the root has depth 1. A directory is
  listed only if its depth is `<= max_depth`; deeper directories are recorded (as entries)
  and skipped with reason `depth_limit`.
- If the root itself fails the identity check (it was replaced after validation), the
  inventory is empty with a `changed_during_scan` gap at the root: an empty but
  incomplete inventory, never an empty complete one.

### 5.3 Exclusions

A directory is excluded (recorded, not traversed) if its name, compared case-insensitively
after NFC normalization, matches one of the following, at any depth:

| Group (ID) | Names |
|---|---|
| Version control (`version_control`) | `.git`, `.hg`, `.svn`, `.bzr`, `_darcs`, `.jj` |
| Virtual environments (`virtual_environment`) | `.venv`, `venv`, `.virtualenv`, `virtualenv`, `.conda`; and any directory that directly contains a regular file named `pyvenv.cfg` |
| Dependencies (`dependencies`) | `node_modules`, `bower_components`, `jspm_packages`, `vendor`, `.bundle`, `.yarn`, `.pnpm-store`, `site-packages` |
| Caches (`caches`) | `__pycache__`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`, `.hypothesis`, `.tox`, `.nox`, `.cache`, `.gradle`, `.ipynb_checkpoints`, `.parcel-cache`, `.turbo`, `.sass-cache`, `.eggs` |
| Generated artifacts (`generated_artifacts`) | `build`, `dist`, `target`, `out`, `htmlcov`, `coverage`, `.next`, `.nuxt`, `.svelte-kit`, `.terraform`, `.serverless`, `bin` and `obj` only when a sibling `*.csproj`/`*.fsproj`/`*.vbproj` file exists, and any directory whose name ends with `.egg-info` |

Additional rules:

- The root itself is never excluded, even if its name matches.
- A regular file named `.git` (Git worktree or submodule pointer) is recorded but not read.
- The `pyvenv.cfg` marker check uses the directory's own listing and `lstat` (the marker
  must be a regular file); it never reads the file. The listing counts toward
  `max_entries` (Section 5.7) but is then discarded: no entry, gap or statistic from inside
  the excluded directory is recorded.
- The .NET `bin`/`obj` condition requires a sibling regular file (not a link) with one of
  the listed suffixes.
- An entry with an excluded name that is a link (for example a junction named
  `node_modules`) is a link, not an exclusion.
- Exclusion is by name only. A source directory that happens to be called `build` or
  `vendor` is excluded; this is a documented limitation (Section 12).
- Exclusion is not a completeness gap: excluded content is out of scope by definition.
- Every excluded directory appears in `scan.excluded` with the matching exclusion group.

### 5.4 Safe File Reading

Only the `FileReader` in `reader.py` reads regular files of the inventory. A `.git`
pointer file at any depth is ineligible. Each eligible file may be requested at most once.
Other requests raise `ValueError`
without touching the file system (a programming error, not a scan outcome). Reads follow
this procedure:

1. **Budget check** (Section 5.5): if the planned number of bytes exceeds the remaining
   budget, the file is refused before anything else happens.
2. **Revalidation before opening.** The root and every ancestor directory are checked with
   `os.lstat` against their recorded identities (each MUST still be a directory, not a
   link or reparse point). Then the file is checked with `os.lstat`: if it is now offline,
   the reason is `offline_file`; if it is not a regular file, is a reparse point, or its
   identity, size or modification time differs from the inventory, the reason is
   `changed_during_scan`. Nothing is opened when revalidation fails.
3. **Open** with `os.open` and flags `O_RDONLY | O_BINARY (Windows) | O_NOINHERIT (Windows) |
   O_CLOEXEC | O_NOFOLLOW (POSIX) | O_NONBLOCK (POSIX)`, using the raw names recorded
   during traversal. `O_NOFOLLOW` defeats a final component swapped for a symbolic link
   (`ELOOP` -> `changed_during_scan`); `O_NONBLOCK` prevents blocking if it was swapped for
   a FIFO.
4. **Descriptor check.** `os.fstat` of the descriptor MUST show a regular file, not a
   reparse point, with the recorded identity, size and modification time; otherwise
   `changed_during_scan` and no byte is read.
5. **Bounded read** in chunks of at most 64 KiB with `os.read`, up to a limit computed in
   advance (Section 5.5). No unbounded read primitive is used, regardless of the size the
   file system reports.
6. **Check after reading.** `os.fstat` is repeated. If the metadata changed or the number of
   bytes read differs from the planned number (the file grew or shrank during the read),
   the file is `changed_during_scan` and its content is discarded.
   In the descriptor-relative mode (Section 5.11), steps 2 and 3 are performed relative to
   descriptors: the root is opened and its identity verified, every ancestor is opened
   with `O_DIRECTORY | O_NOFOLLOW` relative to its verified parent and verified with
   `os.fstat`, the file is checked with `os.stat(name, dir_fd=parent,
   follow_symlinks=False)` and opened by its raw name relative to the verified parent.
   A link in place of any component fails the open (`ELOOP`, or `EMLINK` on some BSDs)
   and is reported as `changed_during_scan`; a directory with another identity is
   reported the same way. All directory descriptors are closed before the file is read.
7. The descriptor is always closed (`try/finally`), and the bytes actually read are
   charged to the budget in the same `finally` block, also for rejected reads. Files are
   never opened for writing.
8. `OSError` is mapped to `changed_during_scan` (`ENOENT`, `ENOTDIR`: the entry vanished),
   `permission_denied` (`EACCES`, `EPERM`) or `io_error` (all other errno values);
   `detail` carries the errno symbolic name (for example `EIO`) and never a localized
   message.

Guarantees, best-effort detection and residual risk:

- *Enforced:* only inventoried regular files are opened, read-only and at most once; no
  byte is read from a descriptor whose identity, type, size or modification time differs
  from the inventory; every read is bounded by the per-file and total limits; every byte
  read is counted; content is never exposed by `repr`, `str`, exceptions or generic
  serialization (Section 4.3).
- *Best-effort race detection:* ancestor and file revalidation before opening, the
  descriptor check and the check after reading detect changes that persist across a
  check. A change that is made and reverted between two checks, or that preserves
  identity, size and modification time (for example an in-place rewrite within the
  timestamp resolution), cannot be detected.
- *Residual risk (path-based mode, Windows):* a precisely timed replacement of an ancestor
  directory between its revalidation and the `open` call can redirect the open; the
  descriptor identity check then rejects the file before any byte is read, unless the
  redirected file has the recorded identity, size and modification time. `O_NOFOLLOW` is
  unavailable on Windows. Opening a redirected path may touch an out-of-tree file before it
  is rejected (Section 12, L9 and L14).
- *Residual risk (descriptor-relative mode, POSIX):* no path below the root is resolved
  through a link, so a substituted link cannot redirect an open. A directory that is
  *moved* (not replaced) while a descriptor to it is held keeps its identity and is still
  read through that descriptor; the post-listing walk detects a directory moved out of the
  tree before its entries are recorded, but a file read can complete inside a directory
  that is moved during that read. Renames, in-place rewrites that preserve identity, size
  and modification time, and changes reverted between checks remain undetectable. The
  root path itself is resolved once by `os.path.realpath`; links in its ancestors are
  outside the scanned tree. RepoAudit does not claim race-free or sandbox-grade isolation
  on any platform.

### 5.5 Read Scheduling and Budget

- Content analysis (`analysis.py`) requests every eligible regular file once under one
  read budget. It requests *priority files* first in sort-key order, then the other files
  in sort-key order. Priority files have a recognized document, manifest, CI or tool
  configuration name in the locations specified by their rules, including `.gitignore`
  and `.gitattributes`. `FileReader` serves files in the order requested.
- A file larger than `max_file_bytes` (by the inventory size) is *oversized*: only its
  first `binary_sniff_bytes` bytes are read for classification.
- *Planned bytes* of a file: `binary_sniff_bytes` if oversized, otherwise its inventory
  size. If the planned bytes exceed the remaining budget, that file and every later
  requested file is recorded with reason `read_budget_exhausted` (`bytes_read = 0`) and is
  not opened. Once exhausted, the budget stays exhausted even for files that would fit, so
  the outcome depends only on the order of requests.
- *Read limit:* for a file that is not oversized, one extra probe byte is requested so that
  growth is detected, but never more than the remaining budget; for an oversized file
  exactly the planned bytes. Hence the total bytes read never exceed
  `max_total_read_bytes`.
- Every byte read counts against `max_total_read_bytes`, including the sniff prefix of
  oversized files and the bytes of reads that were rejected because the file changed or
  an error occurred. Retained content is therefore bounded by the budget.

### 5.6 Classification and Decoding

- Binary: a file is binary if its first `binary_sniff_bytes` bytes contain a NUL byte and do
  not start with a UTF-16 byte-order mark. Binary files are out of scope for content rules.
- Oversized binary files are out of scope (not a gap). Oversized non-binary files are
  in-scope but unread: reason `file_too_large`.
- Text decoding for rules that need text: UTF-8 with an optional BOM (`utf-8-sig`), or
  UTF-16 when a UTF-16 BOM is present. Any other content is `unsupported_encoding`.
  Decoding is strict; no replacement characters are silently introduced.
- Secret matching operates on raw bytes with ASCII-only patterns, so it also covers text in
  other ASCII-compatible encodings. UTF-16 files are decoded and re-encoded as UTF-8 before
  matching.
- Line count: number of `\n` bytes, plus one if the file is non-empty and does not end with
  `\n` (computed on the UTF-8 form for UTF-16 files and on the raw bytes otherwise,
  including files with an unsupported encoding). CRLF and LF files yield equal counts. A
  file consisting only of a UTF-8 BOM has one line.
- Non-oversized binary files are classified `binary` without a skip; only the
  classification prefix is inspected, although the whole file was read and charged.
- A file with an unsupported encoding is a `text` read with encoding `unsupported` and the
  diagnostic `unsupported_encoding`; its raw bytes are retained, but `Content.text()`
  refuses to decode them.

### 5.7 Resource Limits

Limits are constants in version 0.1.0 (not configurable from the CLI, so that reports are
comparable). The library API accepts a `ScanLimits` instance so tests can use small values.

| Limit | Default | Behavior when reached |
|---|---|---|
| `max_depth` | 32 | Deeper directories recorded as `depth_limit`; traversal incomplete. |
| `max_entries` | 50,000 | Traversal stops; remaining directories recorded as `entry_limit`; traversal incomplete. |
| `max_directory_entries` | 10,000 | A directory with more entries is not listed at all (deterministic); recorded as `directory_entry_limit`; traversal incomplete. |
| `max_file_bytes` | 2,097,152 (2 MiB) | File is oversized (Section 5.6). |
| `max_total_read_bytes` | 67,108,864 (64 MiB) | Remaining files recorded as `read_budget_exhausted`. |
| `binary_sniff_bytes` | 8,192 | Size of the classification prefix. |
| `max_secret_hits_per_file` | 100 | Further matches in the file are counted but not located. |
| `max_findings_per_rule` | 50 | Keep up to 50 located or concrete findings, then one `*.truncated` summary when additional occurrences exist. |
| `max_evidence_items` | 20 | Further evidence items are summarized as `... and N more`. |
| `max_listed_skips` | 500 | `scan.skipped` lists the first 500 skips in order; `scan.skipped_total` carries the full count. |
| `large_file_bytes` | 10,485,760 (10 MiB) | Threshold used by rule STR-004. |
| `max_source_lines` | 1,000 | Threshold used by rule MNT-005. |

`ScanLimits` validation: every field is an `int` (not `bool`) greater than zero;
`binary_sniff_bytes <= max_file_bytes <= max_total_read_bytes`;
`max_directory_entries <= max_entries`. Invalid combinations raise `ValueError` at
construction.

Scope and accounting of the traversal limits (they bound the work performed, not only the
retained entries):

- `max_entries` is global. It counts every name taken from any `os.scandir` iterator,
  including names of listings that are later discarded (a failed listing, a directory
  over `max_directory_entries`, a directory excluded by the `pyvenv.cfg` marker), excluded
  directories and links. Contents of excluded directories and links are never listed and
  never counted.
- `max_directory_entries` applies per directory. Each listing takes at most
  `min(max_directory_entries, remaining) + 1` names, where `remaining` is `max_entries`
  minus the names already counted. With `n` names taken: if `n > remaining`, the entry
  limit is reached: the directory and every directory still queued are recorded as
  `entry_limit` and traversal stops; otherwise, if `n > max_directory_entries`, the
  directory is recorded as `directory_entry_limit` and traversal continues with the next
  directory; otherwise the listing is admitted. A listing that uses the budget exactly is
  admitted, and an empty directory is listed even when the budget is exactly used.
- Consequently at most `max_entries + 1` names are ever taken, at most
  `max_directory_entries + 1` from one directory, and no directory listing is
  materialized beyond these caps. Which directories are affected depends only on the tree
  and the breadth-first order, never on the order in which names are returned, because
  every listing is all-or-nothing (Section 5.2).
- `max_depth` applies per directory: directories deeper than `max_depth` are recorded but
  not listed.
- `max_file_bytes` and `binary_sniff_bytes` apply per file and `max_total_read_bytes`
  globally (Section 5.5). Refused files consume no budget; every byte actually read does.

Wall-clock time limits are deliberately not used because they are not deterministic.

### 5.8 Structured File Parsing

| File (root only) | Parser | Failure handling |
|---|---|---|
| `pyproject.toml` | `tomllib.loads` on decoded text | `TOMLDecodeError`, `RecursionError`, decoding errors -> diagnostic `malformed_file` |
| `package.json` | `json.loads` | `JSONDecodeError`, `RecursionError` -> `malformed_file` |
| `setup.cfg`, `tox.ini` | `configparser.ConfigParser(interpolation=None, strict=False)` | `configparser.Error` -> `malformed_file` |

A malformed or unreadable structured file provides no interpreted or line evidence.
A location-only predicate can still use its name and size. A rule that needs its content
reports `inconclusive` unless other evidence decides it (Section 6.2). JSON requires an
object and rejects non-standard numeric constants. TOML tool tables use their actual
nested keys. The facts retain only the recognized keys, sections and booleans needed by
the rules. A malformed file produces a diagnostic with a fixed parser label (`TOML`, `JSON`,
`INI`) and a 1-based line number when the parser exposes it as structured data. Parser
messages can quote file content, so the diagnostic keeps only the label and numeric location.

### 5.9 Paths, Ordering and Display

- Internally, paths are `RelPath` objects: a tuple of NFC-normalized name components.
- Sort key: the tuple of components, each compared by Unicode code point. This order is
  identical on all platforms for identical names.
- Recognized-name matching (Appendix A) uses `str.casefold()` on NFC names on every
  platform, so results do not depend on file-system case sensitivity.
- Display paths join components with `/` and show the root as `.`. Each literal backslash
  is doubled. Surrogate escapes U+DC80-U+DCFF become `\xNN`, including Windows names
  containing an unpaired surrogate in that range. Other code points for which
  `str.isprintable()` is false become `\uXXXX` or `\UXXXXXXXX`, depending on their range.
  This includes lone surrogates, controls, bidi markers, format characters and separators
  other than ASCII space. Hexadecimal digits are uppercase. Reports and diagnostics use
  the display representation. Unicode classification uses the Python runtime's Unicode
  database.

### 5.10 Skip Reasons and Completeness

| Reason | Completeness effect | Meaning |
|---|---|---|
| `link_not_followed` | none (policy) | Link recorded, not followed or read. |
| `special_file` | none (policy) | FIFO, socket or device; never opened. |
| `excluded` | none (policy) | Directory excluded by Section 5.3 (listed in `scan.excluded`). |
| `oversized_binary` | none (policy) | Out of scope for content rules. |
| `offline_file` | gap | Cloud placeholder or offline file; not opened. |
| `unsupported_reparse_point` | gap | Windows non-link reparse point; not opened or traversed. |
| `depth_limit` | gap | Directory below `max_depth` not listed. |
| `entry_limit` | gap | Directory not listed because `max_entries` was reached. |
| `directory_entry_limit` | gap | Directory with more than `max_directory_entries` entries. |
| `permission_denied` | gap | Listing or reading failed with `EACCES`/`EPERM`. |
| `io_error` | gap | Any other `OSError`. |
| `file_too_large` | gap | In-scope text file larger than `max_file_bytes`. |
| `read_budget_exhausted` | gap | Not read because the total read budget was exhausted. |
| `changed_during_scan` | gap | Entry, directory or file changed, was replaced or disappeared between listing, revalidation and read. |
| `name_collision` | gap | Entry whose NFC-normalized name equals that of a sibling; it cannot be represented and is not inspected. |

Diagnostic codes that do not create a coverage gap but may make individual rules
inconclusive: `malformed_file`, `unsupported_encoding`.

`scan.complete` is `true` if and only if no skip with a *gap* effect was recorded
(`Inventory.complete`, plus read skips recorded during analysis). A permission error or
I/O error while listing a directory makes that directory and its subtree uninspected; the
directory appears in `incomplete_directories`, as does a directory with a child that
could not be inspected (`lstat` failure, name collision) and any directory-like entry
that could not be listed (limit, offline, non-link reparse point). Exclusions are not
gaps: excluded content is out of scope, whereas a gap is evidence that could exist but
was not inspected. A failed listing or read never yields an empty successful result: the
corresponding skip is always recorded.
`scan.incomplete_reasons` lists the distinct gap reasons in the order of the table above.
An incomplete scan is never silent: it is reported in every format, and the CLI prints a
warning on standard error (Section 8.4).

### 5.11 File-System Access Modes

Traversal (Section 5.2) and reads (Section 5.4) use one of two access modes, chosen once
per process from the primitives the platform provides. The primitives are inspected once,
when the scanner module is imported, so the mode cannot change during a run. The mode never
changes the report: the same tree yields the same bytes in both modes.

- **Descriptor-relative mode (POSIX; release gate RG-1).** Required primitives:
  `os.O_DIRECTORY`, `os.O_NOFOLLOW`, `os.open` and `os.stat` in `os.supports_dir_fd`,
  `os.stat` in `os.supports_follow_symlinks` and `os.scandir` in `os.supports_fd`.
  The validated root is opened once per traversal with
  `O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK` and its identity
  `(st_dev, st_ino)` is compared with the identity recorded at validation. Every other
  directory is reached from a duplicate of the root descriptor, one recorded raw name at a
  time, with the same flags and `dir_fd` set to the verified parent; each component's
  `os.fstat` identity MUST equal the identity recorded when it was discovered. Listing
  uses `os.scandir(descriptor)`; entry metadata uses
  `os.stat(name, dir_fd=descriptor, follow_symlinks=False)`. Files are opened with the
  flags of Section 5.4 step 3 and `dir_fd` set to their verified parent directory. No
  absolute path below the root is opened or resolved.
- **Descriptor lifecycle.** Every descriptor is owned by exactly one function and closed in
  a `finally` block on success, refusal, `OSError` and any other exception. The walk
  closes each parent as soon as the child is open. At most four descriptors are open at
  once (root, listed directory, and two during the post-listing walk, or root, parent and
  file during a read), independent of tree depth and width. The reader holds no
  descriptor between reads. A failure to open a directory descriptor, including
  descriptor exhaustion (`EMFILE`, `ENFILE`), is recorded as a gap with the mapped reason
  of Section 5.4 step 8, and traversal continues with the next directory.
- **Path-based mode (Windows).** `os.supports_dir_fd` is empty and directories cannot be
  opened as descriptors. Traversal and reads use absolute paths built from recorded raw
  names, with the `lstat` identity revalidation of Sections 5.2 and 5.4 (Limitations L9
  and L14, release gate RG-3).
- **POSIX without the primitives.** A POSIX platform that lacks any required primitive is
  refused with error `unsupported_platform` (exit 2) before traversal starts. RepoAudit
  never silently uses the weaker path-based mode on POSIX.
- **Verification status.** Phase 5A implemented the descriptor-relative mode and verified
  it on Windows through emulated primitives (T-RG-002). The real POSIX regression tests
  (T-RG-001) skip on Windows through capability probes and are mandatory in CI on Linux
  and macOS. They passed on Ubuntu 26.04 (x86_64) and macOS 26 (arm64) with CPython 3.12,
  3.13 and 3.14, with descriptor-relative mode recorded as active (Section 11.4, status).
  Other POSIX systems, architectures and file systems are not verified.

---

## 6. Evaluation and Scoring

### 6.1 Rule Statuses

| Status | Points | Meaning |
|---|---|---|
| `pass` | full weight | Affirmative evidence satisfies the rule. |
| `fail` | 0 | The rule is not satisfied: required evidence is confirmed absent, a violation was found, a measured value misses its threshold, there is nothing to verify (no vacuous credit), or the prerequisite failed. |
| `inconclusive` | 0 | The rule could not be decided because evidence could not be inspected (scan gap, unreadable, unsupported encoding, malformed, link). |

There is no partial credit and no "not applicable" status: every rule always contributes
either its full weight or zero, so the maximum is always exactly 100.

### 6.2 Evidence Semantics

Missing evidence MUST NOT be treated as evidence of absence. RepoAudit distinguishes
*confirmed absence* (every location where the evidence could exist was fully inspected and
it was not found) from evidence that is *not inspectable* (it could exist in a location
that was not, or could not be, inspected). Only confirmed absence can produce `fail`; not
inspectable evidence produces `inconclusive`. Every rule result carries a `basis` that
records which case applied.

Every rule belongs to one of the following archetypes, and its detailed definition
(Section 7) states its candidates or subject set and its *scope* (the directories that must
be fully listed for a decision).

**Presence rule** (something good must exist):

1. `pass` / `evidence_found` if at least one candidate provides affirmative evidence,
   regardless of scan completeness elsewhere.
2. Otherwise `inconclusive` / `evidence_not_inspectable` if any candidate location was not
   fully examined: a directory in the rule's scope was not fully listed, or a matching
   candidate was a link, offline, a non-link reparse point, unreadable, oversized, malformed
   or undecodable.
3. Otherwise `fail` / `evidence_absent` (confirmed absence).

**Absence rule** (something bad must not exist):

1. `fail` / `violation_found` if at least one violation is found, regardless of scan
   completeness.
2. Otherwise `inconclusive` / `evidence_not_inspectable` if any member of the subject set
   (or any location where a member could exist) was not fully examined.
3. Otherwise `fail` / `no_subject` with finding code `<RULE>.no-subject` (severity `info`)
   if the subject set is empty. *No vacuous credit:* an empty repository earns no points
   for lacking secrets.
4. Otherwise `pass` / `no_violation`.

**Measurement rule** (a count or ratio over a defined scope):

1. `inconclusive` / `evidence_not_inspectable` if the measured scope was not fully listed
   (the whole tree for TST-002; the root directory for STR-006).
2. Otherwise `fail` / `no_subject` if the rule defines an empty-subject case and it applies.
3. Otherwise `pass` / `within_threshold` or `fail` / `threshold_not_met`.

Permitted status and basis combinations (enforced by the `RuleResult` model):

| Archetype | `pass` | `fail` | `inconclusive` |
|---|---|---|---|
| presence | `evidence_found` | `evidence_absent`, `prerequisite_failed` | `evidence_not_inspectable`, `prerequisite_inconclusive` |
| absence | `no_violation` | `violation_found`, `no_subject`, `prerequisite_failed` | `evidence_not_inspectable`, `prerequisite_inconclusive` |
| measurement | `within_threshold` | `threshold_not_met`, `no_subject`, `prerequisite_failed` | `evidence_not_inspectable`, `prerequisite_inconclusive` |

The prerequisite bases are permitted only for rules that declare a prerequisite. A `pass`
result has no findings; a `fail` result has at least one finding; an `inconclusive` result
has no findings and at least one inconclusive reason.

### 6.3 Prerequisites

A rule MAY name one prerequisite rule. Before evaluating a rule, the engine evaluates its
prerequisite (memoized, so every rule is evaluated exactly once):

- prerequisite `fail` -> the rule is `fail` / `prerequisite_failed` with summary
  "Prerequisite <ID> is not satisfied." and finding code `<RULE>.prerequisite`;
- prerequisite `inconclusive` -> the rule is `inconclusive` / `prerequisite_inconclusive`;
- prerequisite `pass` -> the rule is evaluated normally.

Prerequisites MUST form an acyclic graph (validated by tests). Results are reported in
catalog order regardless of evaluation order.

### 6.4 Score Computation

- `points(rule) = weight if status == pass else 0`.
- `category.score = sum(points)` over its rules; `category.max_points` is fixed.
- `score = sum(category.score)`; `max_score = 100`.
- `inconclusive_points = sum(weight)` over `inconclusive` rules.
- `score_upper_bound = score + inconclusive_points`. This is an arithmetic bound that
  assigns all unresolved weights. Prerequisites or overlapping evidence can prevent
  those rules from passing together.
- All scores are integers.

Invariants (asserted by the engine and tested):

- I1. `0 <= score <= score_upper_bound <= 100`, and likewise per category against
  `max_points`.
- I2. `score == 100` if and only if every rule passed.
- I3. `score_upper_bound == 100` if and only if no rule failed.
- I4. `score == 100` implies `scan.complete`. This follows from SEC-002: every coverage gap
  (Section 5.10) either leaves the traversal incomplete or leaves an in-scope or
  unclassified file unread, so SEC-002 is `fail` or `inconclusive` whenever the scan is
  incomplete.

### 6.5 Threshold Semantics

- `--fail-under SCORE` accepts a finite decimal number in `[0, 100]` (for example `75`,
  `72.5`). Accepted syntax: one to three digits, optionally followed by `.` and one to six
  digits (regular expression `^[0-9]{1,3}(\.[0-9]{1,6})?$`). Signs, exponents, whitespace,
  underscores, `nan`, `inf`, negative values and values above 100 are rejected with exit
  code 2 and error code `invalid_threshold`. Restricting the syntax keeps parsing
  locale-independent and guarantees that no accepted value rounds across an integer.
- The threshold is compared against `score` (the conservative lower bound): the audit fails
  the threshold if and only if `score < threshold`. A score equal to the threshold
  satisfies it.
- Consequently an incomplete scan can cause a threshold failure but never a false success.

### 6.6 Rule Failures Caused by Defects

Rules MUST handle all expected conditions (missing files, malformed input, I/O gaps) by
returning a status. An unexpected exception inside rule evaluation indicates a defect in
RepoAudit: the CLI MUST abort with exit code 2 and MUST NOT emit a report, because a report
built around a crashed rule would be misleading. The engine never converts an exception
into a status: it re-raises it as `RuleDefectError` naming the rule (Section 4.2,
`engine.py`).

### 6.7 Evidence Availability and Scope

Evidence about a file is available at four successive levels. A rule states the level it
needs; when a relevant file does not reach that level, the rule cannot treat the file as
evidence of absence and records an *evidence issue* instead.

| Level | Reached when | Issue codes when not reached |
|---|---|---|
| Listed | The entry is a non-excluded regular file in a fully listed directory | the gap reason of the unlisted directory; the gap reason of an entry whose kind is unknown (`lstat` failure or `name_collision`); `link_not_followed`, `offline_file` or `unsupported_reparse_point` for a matching entry that is not a regular file |
| Read | The file was read completely (Section 5.4) | the read skip reason (`file_too_large`, `read_budget_exhausted`, `permission_denied`, `io_error`, `changed_during_scan`, `offline_file`) |
| Decoded | The file is text in a supported encoding (Section 5.6) | `binary_content` (including oversized binary files), `unsupported_encoding` |
| Interpreted | A structured file parsed successfully (Section 5.8) | `malformed_file` |

Inconclusive reasons of a rule result are the distinct issue codes that prevented a
decision, in this fixed order: the gap reasons in the order of Section 5.10, then
`link_not_followed`, `binary_content`, `unsupported_encoding`, `malformed_file`,
`prerequisite_inconclusive`.

**Scope.** Each rule examines either named *locations* (the root, `docs/`, `.github/`, the
CI directories of Appendix A.9, `.husky/`, `tests/`) or the *whole tree*.

- A location is *listed* if it and every ancestor is a fully listed directory. It is
  *absent* if an ancestor is listed and contains no entry with the location's name
  (compared case-insensitively), or the entry with that name is a regular or special file.
  An excluded location is out of scope and contributes nothing. Otherwise (the location or
  an ancestor was not listed, is a link, offline, a non-link reparse point, or an entry
  whose kind is unknown) it is *not inspectable* and contributes its issue codes.
- Within a listed location, only entries whose name matches the rule's candidate predicate
  are relevant. A gap elsewhere in the tree does not affect a location-scoped rule.
  Directories and special files with a matching name are not candidates.
- If one case-insensitive location name matches several directories, evaluate the listed
  branches and retain issues from unavailable branches. An affirmative observation in a
  listed branch still decides a presence rule.
- For whole-tree rules, every unlisted directory and every entry of unknown kind is
  relevant, because it could hide any file. A non-directory offline or non-link reparse
  entry is relevant only if its name matches the rule's subject predicate (for STR-004 and
  SEC-002 every such entry is relevant, because its size and content are unknown).
- *Traversal incomplete* in Section 7.4 means exactly: an unlisted directory or an entry of
  unknown kind exists. Read gaps are not traversal gaps; they affect only rules that need
  the content of the unread file (SEC-002, MNT-005 and the content-based presence rules).
- Links are recorded but never followed (Section 5.2). A link whose name matches a
  presence rule's candidate predicate makes the rule inconclusive if no other evidence
  passes it (Section 6.2). Links are not regular files: they are not members of the subject
  sets of STR-004, TST-002, MNT-005 and SEC-002 and never make those rules inconclusive
  (Limitation L7). SEC-003 checks link names; STR-005 checks every entry name.
- Binary files, including oversized binary files, are out of scope for content rules
  (Section 5.6): they are not members of the subject sets of SEC-002 and MNT-005. A rule
  that needs decoded text from a specific file (for example the primary README) reports
  `binary_content` when that file is binary.
- Files with an unsupported encoding are still scanned for secrets (raw bytes, Section 10)
  and still have a raw-byte line count (MNT-005). Rules that need decoded text from them
  report `unsupported_encoding`.
- A confirmed counterexample decides an absence rule (`fail` / `violation_found`)
  regardless of unavailable evidence elsewhere, and affirmative evidence decides a presence
  rule (`pass` / `evidence_found`) regardless of unavailable evidence elsewhere (Section
  6.2). Neither unavailable evidence nor an apparently complete listing is ever treated as
  confirmed absence of file *content*.
- A `name_collision` gap is itself a STR-005 case collision: two sibling names are equal
  after NFC normalization and therefore also after casefolding.

Evidence dependencies of each rule (L = listing of the scope, R = file read,
D = decoded text, P = successful parse):

| Rule | Scope | Needs | Rule | Scope | Needs |
|---|---|---|---|---|---|
| DOC-001 | root | L | TST-004 | CI locations | L, R, D |
| DOC-002..004 | root (primary README) | L, R, D | TST-005 | root, `.github/`, CI locations | L; R, D, P for configuration files |
| DOC-005 | root | L, R, D | CI-001 | CI locations | L |
| DOC-006 | root, `docs/` | L | CI-002..005 | CI locations (CI-005 also root) | L, R, D |
| DOC-007 | root, `docs/`, `.github/` | L | SEC-001 | root, `docs/`, `.github/` | L |
| STR-001, STR-003 | root | L, R, D | SEC-002 | whole tree | L, R (raw bytes) |
| STR-002 | root | L | SEC-003 | whole tree | L (names) |
| STR-004 | whole tree | L (sizes) | SEC-004 | root | L, R, D |
| STR-005 | whole tree | L (names) | SEC-005 | root, `.github/`, `.gitlab/` | L |
| STR-006 | root | L | MNT-001, MNT-006 | root | L; R, D, P for manifests |
| TST-001 | whole tree | L (names) | MNT-002 | root | L |
| TST-002 | whole tree | L (names) | MNT-003 | root, `.husky/` | L |
| TST-003 | root, `tests/` | L; R, D, P for manifests | MNT-004 | root | L; R, D for requirements files |
| | | | MNT-005 | whole tree | L, R (line count) |

---

## 7. Rule Catalog

### 7.1 Categories

| Order | Category ID | Title | Max points | Rules |
|---|---|---|---|---|
| 1 | `documentation` | Documentation | 20 | 7 |
| 2 | `structure` | Repository structure | 15 | 6 |
| 3 | `testing` | Testing | 20 | 5 |
| 4 | `ci_cd` | CI/CD | 15 | 5 |
| 5 | `security` | Security hygiene | 20 | 5 |
| 6 | `maintainability` | Maintainability | 10 | 6 |
| | | **Total** | **100** | **34** |

Rule ID format: `^(DOC|STR|TST|CI|SEC|MNT)-[0-9]{3}$`. IDs are stable: an ID is never
reused or renumbered; a retired rule keeps its ID reserved.

### 7.2 Rule Summary

<!-- rule-table:begin -->
| Rule ID | Category | Title | Weight | Archetype | Confidence | Failure severity | Prerequisite |
|---|---|---|---|---|---|---|---|
| DOC-001 | documentation | README file present at root | 4 | presence | deterministic | medium | - |
| DOC-002 | documentation | README has substantive content | 2 | presence | heuristic | low | DOC-001 |
| DOC-003 | documentation | README documents installation | 3 | presence | heuristic | low | DOC-001 |
| DOC-004 | documentation | README documents usage | 3 | presence | heuristic | low | DOC-001 |
| DOC-005 | documentation | License file present with content | 4 | presence | deterministic | medium | - |
| DOC-006 | documentation | Changelog present | 2 | presence | deterministic | low | - |
| DOC-007 | documentation | Contribution guide present | 2 | presence | deterministic | low | - |
| STR-001 | structure | Git ignore file defines patterns | 3 | presence | deterministic | medium | - |
| STR-002 | structure | Project manifest present at root | 4 | presence | deterministic | medium | - |
| STR-003 | structure | Git attributes file defines rules | 2 | presence | deterministic | low | - |
| STR-004 | structure | No files larger than 10 MiB | 2 | absence | deterministic | low | - |
| STR-005 | structure | File names are portable across platforms | 2 | absence | deterministic | low | - |
| STR-006 | structure | Root directory is not cluttered | 2 | measurement | deterministic | low | - |
| TST-001 | testing | Test files present | 6 | presence | heuristic | medium | - |
| TST-002 | testing | Test-to-source file ratio of at least 10 percent | 4 | measurement | heuristic | low | - |
| TST-003 | testing | Test runner configuration present | 4 | presence | heuristic | low | - |
| TST-004 | testing | CI runs automated tests | 4 | presence | heuristic | medium | CI-001 |
| TST-005 | testing | Test coverage measurement configured | 2 | presence | heuristic | low | - |
| CI-001 | ci_cd | CI configuration present | 5 | presence | deterministic | medium | - |
| CI-002 | ci_cd | CI runs static analysis | 3 | presence | heuristic | low | CI-001 |
| CI-003 | ci_cd | CI action references pinned to commit SHAs | 3 | absence | heuristic | medium | CI-001 |
| CI-004 | ci_cd | CI does not pipe remote scripts into a shell | 2 | absence | heuristic | medium | CI-001 |
| CI-005 | ci_cd | Build or release automation present | 2 | presence | heuristic | low | CI-001 |
| SEC-001 | security | Security policy present | 4 | presence | deterministic | medium | - |
| SEC-002 | security | No potential secrets detected | 8 | absence | heuristic | high | - |
| SEC-003 | security | No sensitive files present | 4 | absence | heuristic | high | - |
| SEC-004 | security | Git ignore file excludes environment files | 2 | presence | deterministic | low | STR-001 |
| SEC-005 | security | Dependency update automation configured | 2 | presence | deterministic | low | - |
| MNT-001 | maintainability | Linter or formatter configured | 3 | presence | deterministic | low | - |
| MNT-002 | maintainability | EditorConfig present | 1 | presence | deterministic | info | - |
| MNT-003 | maintainability | Pre-commit hook framework configured | 1 | presence | deterministic | info | - |
| MNT-004 | maintainability | Dependency lockfile present | 2 | presence | heuristic | low | - |
| MNT-005 | maintainability | No source file exceeds 1,000 lines | 2 | absence | deterministic | low | - |
| MNT-006 | maintainability | Static type checking configured | 1 | presence | heuristic | info | - |
<!-- rule-table:end -->

### 7.3 Weight Verification

| Category | Rule weights | Sum | Required |
|---|---|---|---|
| documentation | 4 + 2 + 3 + 3 + 4 + 2 + 2 | 20 | 20 |
| structure | 3 + 4 + 2 + 2 + 2 + 2 | 15 | 15 |
| testing | 6 + 4 + 4 + 4 + 2 | 20 | 20 |
| ci_cd | 5 + 3 + 3 + 2 + 2 | 15 | 15 |
| security | 4 + 8 + 4 + 2 + 2 | 20 | 20 |
| maintainability | 3 + 1 + 1 + 2 + 2 + 1 | 10 | 10 |
| **Total** | | **100** | **100** |

The test suite enforces these sums against the implemented catalog and against the table in
Section 7.2 (the table is delimited by `rule-table` markers so it can be parsed).

### 7.4 Rule Definitions

Common conventions: "root" means directly in the root directory. "Present" means a
non-excluded regular file (never a link). Names are matched case-insensitively (Section 5.9)
against the catalogs in Appendix A. Every non-pass result carries the rule's recommendation.
Every `fail` produces at least one finding with the rule's failure severity and confidence.

#### Documentation

**DOC-001 - README file present at root** (4, presence, deterministic)
- Candidates: root files whose name is `readme` or `readme.<ext>`, `ext` in Appendix A.1.
- Pass: at least one candidate is a regular file.
- Inconclusive: no regular candidate, but a candidate is a link or offline file.
- Evidence: candidate display paths.
- Primary README (used by DOC-002 to DOC-004): the first regular candidate in extension
  preference order `md, markdown, rst, adoc, asciidoc, org, txt, (none)`, ties broken by
  sort key.
- Recommendation: "Add a README file at the repository root that explains what the project
  does, how to install it and how to use it."

**DOC-002 - README has substantive content** (2, presence, heuristic; prerequisite DOC-001)
- Pass: the primary README decodes as text and contains at least 300 non-whitespace
  characters.
- Inconclusive: the primary README is oversized, unreadable or not decodable.
- Fail finding: `DOC-002.too-short` with the observed count.
- Recommendation: "Expand the README with a project description, installation steps, usage
  examples and links to further documentation."

**DOC-003 - README documents installation** (3, presence, heuristic; prerequisite DOC-001)
- Pass: a heading in the primary README (Section 7.5) matches, case-insensitively, the
  regular expression `\b(install|installation|installing|setup|set up|getting started)\b`.
- Inconclusive: as DOC-002.
- Recommendation: "Add an 'Installation' section to the README describing supported
  platforms, prerequisites and installation commands."

**DOC-004 - README documents usage** (3, presence, heuristic; prerequisite DOC-001)
- Pass: a heading in the primary README matches
  `\b(usage|example|examples|quick ?start|tutorial|how to use)\b`.
- Inconclusive: as DOC-002.
- Recommendation: "Add a 'Usage' section to the README with at least one runnable example."

**DOC-005 - License file present with content** (4, presence, deterministic)
- Candidates: root files matching Appendix A.2.
- Pass: a regular candidate decodes as text with at least 100 non-whitespace characters.
- Inconclusive: no passing candidate, but a candidate is a link, oversized, unreadable or
  undecodable.
- Fail findings: `DOC-005.missing` or `DOC-005.too-short`.
- Recommendation: "Add a LICENSE file containing the full text of the project's license."

**DOC-006 - Changelog present** (2, presence, deterministic)
- Candidates: files matching Appendix A.3 in the root or in `docs/`.
- Pass: a regular candidate with size greater than zero.
- Inconclusive: no passing candidate, and a candidate is a link/offline file or the `docs/`
  listing was incomplete.
- Recommendation: "Add a CHANGELOG file that records notable changes for each release."

**DOC-007 - Contribution guide present** (2, presence, deterministic)
- Candidates: files with stem `contributing` (extensions of Appendix A.1, or none) in the
  root, `docs/` or `.github/`.
- Pass / inconclusive: as DOC-006.
- Recommendation: "Add a CONTRIBUTING file describing how to set up a development
  environment, run tests and submit changes."

#### Repository structure

**STR-001 - Git ignore file defines patterns** (3, presence, deterministic)
- Candidate: root `.gitignore`.
- Pass: decodes as text and has at least one line that, after trimming, is non-empty and
  does not start with `#`.
- Inconclusive: candidate is a link, unreadable, oversized or undecodable.
- Recommendation: "Add a .gitignore file that excludes build outputs, caches, virtual
  environments and local configuration."

**STR-002 - Project manifest present at root** (4, presence, deterministic)
- Candidates: root files matching Appendix A.4.
- Pass: at least one regular candidate.
- Inconclusive: only link/offline candidates.
- Recommendation: "Add a standard project manifest (for example pyproject.toml,
  package.json, Cargo.toml or go.mod) that declares metadata and dependencies."

**STR-003 - Git attributes file defines rules** (2, presence, deterministic)
- Candidate: root `.gitattributes`. Pass condition and inconclusive handling as STR-001.
- Recommendation: "Add a .gitattributes file that normalizes line endings (for example
  '* text=auto eol=lf') and marks binary files."

**STR-004 - No files larger than 10 MiB** (2, absence, deterministic)
- Subject set: all non-excluded regular files (sizes from `lstat`; no reads required).
- Violation: size greater than `large_file_bytes` (10,485,760 bytes). One finding per file,
  `STR-004.large-file`, with the size in bytes.
- Inconclusive: no violation and traversal incomplete.
- Recommendation: "Remove large files from the repository or store them with a dedicated
  large-file mechanism such as Git LFS or release assets."

**STR-005 - File names are portable across platforms** (2, absence, deterministic)
- Subject set: all non-excluded entries (files, directories, links, special files).
- Violations (first applicable finding per entry, in the listed order):
  - name contains a character from `< > : " | ? *` or a code point below U+0020
    (`STR-005.reserved-character`);
  - name's stem (text before the first `.`), case-insensitively, is `CON`, `PRN`, `AUX`,
    `NUL`, `COM0`-`COM9`, `LPT0`-`LPT9`, or `COM`/`LPT` followed by a superscript digit
    `¹ ² ³` (`STR-005.reserved-name`);
  - name ends with a space or a period (`STR-005.trailing-character`);
  - two entries in the same directory have names that are equal after NFC normalization and
    casefolding (`STR-005.case-collision`; reported on the second entry in sort order).
- Inconclusive: no violation and traversal incomplete.
- Recommendation: "Rename files so they are valid and distinct on Windows, macOS and Linux."

**STR-006 - Root directory is not cluttered** (2, measurement, deterministic)
- Measurement: number of regular files in the root whose name does not start with `.`.
- Pass: count is between 1 and 30 inclusive.
- Fail: count is 0 (`STR-006.no-subject`) or greater than 30 (`STR-006.cluttered`, with the
  count).
- Inconclusive: the root listing failed or a non-hidden root name could not be classified
  for the measurement. Metadata and content gaps under subdirectories, and individual
  hidden root names with missing metadata, are outside this count.
- Recommendation: "Move auxiliary files from the repository root into dedicated directories
  such as docs/, scripts/ or config/."

#### Testing

Source and test file classification is defined in Appendix A.5 and A.6.

**TST-001 - Test files present** (6, presence, heuristic)
- Pass: at least one test file exists.
- Inconclusive: no test file found and traversal incomplete.
- Recommendation: "Add automated tests in a dedicated tests/ directory using the standard
  test framework for the project's language."

**TST-002 - Test-to-source file ratio of at least 10 percent** (4, measurement, heuristic)
- Measurement: `T` = number of test files; `S` = number of non-test source files.
- Pass: `T >= max(1, ceil(0.10 * S))`, computed with integer arithmetic
  (`T * 10 >= S` and `T >= 1`).
- Inconclusive: traversal incomplete.
- Fail finding: `TST-002.low-ratio` with `T`, `S` and the required minimum.
- Recommendation: "Increase test coverage of the code base by adding test modules for
  untested source modules."

**TST-003 - Test runner configuration present** (4, presence, heuristic)
- Pass when any of the following holds (Appendix A.7): a dedicated test configuration file
  exists; `pyproject.toml` contains table `tool.pytest.ini_options` or `tool.pytest`;
  `setup.cfg` contains section `tool:pytest`; `tox.ini` exists; `package.json` has a string
  `scripts.test` that does not contain `no test specified`; or a manifest with a built-in
  test runner exists (`go.mod`, `Cargo.toml`, `mix.exs`, `pom.xml`, `build.gradle`,
  `build.gradle.kts`, `Package.swift`, `deno.json`, `deno.jsonc`).
- Inconclusive: no passing evidence and a relevant file is malformed, unreadable or a link.
- Recommendation: "Configure the test runner explicitly (for example [tool.pytest.ini_options]
  in pyproject.toml) so tests run consistently for every contributor."

**TST-004 - CI runs automated tests** (4, presence, heuristic; prerequisite CI-001)
- Pass: a non-comment line of a CI file (Section 7.6) matches a test-command pattern of
  Appendix B.1.
- Inconclusive: no match and a CI file was not read.
- Recommendation: "Add a CI step that runs the full automated test suite on every push and
  pull request."

**TST-005 - Test coverage measurement configured** (2, presence, heuristic)
- Pass when any of the following holds (Appendix A.8): a coverage configuration file
  exists; `pyproject.toml` contains a table under `tool.coverage`; `setup.cfg` or `tox.ini`
  contains a section whose name starts with `coverage:`; `package.json` contains a top-level
  `nyc` or `c8` key or a `jest` object with `collectCoverage` or `coverageThreshold`; or a
  non-comment line of a CI file, `pyproject.toml`, `setup.cfg`, `tox.ini`, `package.json`,
  `jest.config.*` or `vitest.config.*` matches a coverage pattern of Appendix B.2. The four
  structured manifests in Section 5.8 must parse before their line markers can supply evidence.
- Inconclusive: no passing evidence and a relevant file is malformed or unread.
- Recommendation: "Measure test coverage (for example with coverage.py or the coverage
  option of your test runner) and report it in CI."

#### CI/CD

**CI-001 - CI configuration present** (5, presence, deterministic)
- Candidates: CI files (Section 7.6, Appendix A.9).
- Pass: at least one regular CI file with size greater than zero.
- Inconclusive: no passing candidate and a candidate is a link/offline file, or a CI
  location directory listing was incomplete.
- Recommendation: "Add a continuous integration workflow that runs on every push and pull
  request."

**CI-002 - CI runs static analysis** (3, presence, heuristic; prerequisite CI-001)
- Pass: a non-comment CI line matches a static-analysis pattern of Appendix B.3.
- Inconclusive: no match and a CI file was not read.
- Recommendation: "Run a linter, formatter check or type checker in CI."

**CI-003 - CI action references pinned to commit SHAs** (3, absence, heuristic;
prerequisite CI-001)
- Subject set: all CI files. Only GitHub-Actions-style references are analyzed: lines
  matching `^\s*-?\s*uses:\s*["']?([^"'\s#]+)` in any CI file.
- Classification of a reference `R`:
  - starts with `./` -> local, compliant;
  - starts with `docker://` -> compliant only if it ends with `@sha256:` followed by 64
    lowercase hexadecimal characters;
  - otherwise compliant only if it has the form `owner/repo[/path]@<40 lowercase hex>`.
    References without `@`, with tags or branches, or containing `${{` are violations.
- Violation finding: `CI-003.unpinned-action`, with path and line.
- Inconclusive: no violation and a CI file was not read.
- Note: CI files without such references (for example GitLab CI) are examined and pass.
- Recommendation: "Pin every third-party action to a full 40-character commit SHA and record
  the version in a trailing comment; let dependency-update automation propose updates."

**CI-004 - CI does not pipe remote scripts into a shell** (2, absence, heuristic;
prerequisite CI-001)
- Subject set: all CI files.
- Violation: a non-comment line matches a pipe-to-shell pattern of Appendix B.4. Finding
  `CI-004.pipe-to-shell` with path and line.
- Inconclusive: no violation and a CI file was not read.
- Recommendation: "Download scripts to a file, verify a checksum or signature, then execute
  them; prefer pinned, versioned installers or actions."

**CI-005 - Build or release automation present** (2, presence, heuristic; prerequisite
CI-001)
- Pass: a non-comment CI line matches a build/release pattern of Appendix B.5, or a release
  configuration file of Appendix A.10 exists.
- Inconclusive: no passing evidence and a CI file was not read.
- Recommendation: "Automate building distributable artifacts (and, where applicable,
  publishing releases) in CI."

#### Security hygiene

**SEC-001 - Security policy present** (4, presence, deterministic)
- Candidates: files with stem `security` (extensions of Appendix A.1, or none) in the root,
  `docs/` or `.github/`.
- Pass / inconclusive: as DOC-006.
- Recommendation: "Add a SECURITY.md describing supported versions and how to report
  vulnerabilities privately."

**SEC-002 - No potential secrets detected** (8, absence, heuristic)
- Subject set: all in-scope text files (non-binary, non-excluded regular files).
- Violation: a match of any pattern in Section 10. One finding per match, code
  `SEC-002.<pattern-id>`, severity `high`, confidence `heuristic`, with path and line only.
- Inconclusive: no violation, and the traversal was incomplete or any file in the subject
  set (or any file whose classification is unknown) was not fully read. Because every gap
  reason of Section 5.10 falls under one of these conditions, this is equivalent to: no
  violation and `scan.complete` is false.
- No-subject: no in-scope text file exists.
- The report MUST NOT contain the matched value, any part of the matched line, a hash of the
  value or its length.
- Recommendation: "Remove the potential secret from the repository, rotate the credential,
  and purge it from version-control history if it was ever committed."

**SEC-003 - No sensitive files present** (4, absence, heuristic)
- Subject set: all non-excluded regular files and links (names only; no reads).
- Violation: name matches Appendix A.11. Finding `SEC-003.sensitive-file`, severity `high`.
- Inconclusive: no violation and traversal incomplete.
- Recommendation: "Remove private keys, credential stores and environment files from the
  repository, rotate any exposed credentials, and add the patterns to .gitignore."

**SEC-004 - Git ignore file excludes environment files** (2, presence, deterministic;
prerequisite STR-001)
- Pass: a line of the root `.gitignore`, after trimming, is exactly one of `.env`, `/.env`,
  `.env*`, `/.env*`, `.env.*`, `/.env.*`, `*.env`, `*.env*`, `**/.env`, `**/.env*`.
- Recommendation: "Add '.env' (and related patterns such as '.env.*') to .gitignore so local
  environment files are never committed; keep a committed '.env.example' instead."

**SEC-005 - Dependency update automation configured** (2, presence, deterministic)
- Candidates: Appendix A.12.
- Pass: a regular candidate with size greater than zero.
- Inconclusive: only link/offline candidates, or a candidate directory listing incomplete.
- Recommendation: "Enable automated dependency updates (for example Dependabot or Renovate)
  so vulnerable dependencies are upgraded promptly."

#### Maintainability

**MNT-001 - Linter or formatter configured** (3, presence, deterministic)
- Pass: a root file of Appendix A.13 exists; or `pyproject.toml` contains a table
  `tool.ruff`, `tool.black`, `tool.isort`, `tool.pylint`, `tool.flake8`, `tool.autopep8` or
  `tool.yapf`; or `setup.cfg`/`tox.ini` contains section `flake8`, `pylint`, `isort` or
  `pycodestyle`; or `package.json` contains top-level key `eslintConfig` or `prettier`.
- Inconclusive: no passing evidence and a relevant file is malformed, unreadable or a link.
- Recommendation: "Configure a linter and formatter (for example Ruff, ESLint with Prettier,
  golangci-lint or rustfmt) and commit the configuration."

**MNT-002 - EditorConfig present** (1, presence, deterministic)
- Candidate: root `.editorconfig` with size greater than zero.
- Recommendation: "Add an .editorconfig file to keep indentation, encoding and line endings
  consistent across editors."

**MNT-003 - Pre-commit hook framework configured** (1, presence, deterministic)
- Candidates: root `.pre-commit-config.yaml`, `.pre-commit-config.yml`, `lefthook.yml`,
  `lefthook.yaml`, `.lefthook.yml`, `.lefthook.yaml`, or a root `.husky` directory that
  contains at least one regular file. RepoAudit never runs hooks.
- Recommendation: "Configure pre-commit hooks (for example with pre-commit) that run
  formatting and lint checks before each commit."

**MNT-004 - Dependency lockfile present** (2, presence, heuristic)
- Pass: a root lockfile of Appendix A.14 exists with size greater than zero; or a root file
  matching `requirements*.txt` has at least one requirement line and every requirement
  line contains `==` or `===`. Blank lines and lines starting with `#` or `-` after trimming
  are outside the heuristic.
- Inconclusive: no passing evidence and a candidate is a link or not readable.
- Recommendation: "Commit a lockfile (or fully pinned requirements) so builds resolve the
  same dependency versions."

**MNT-005 - No source file exceeds 1,000 lines** (2, absence, deterministic)
- Subject set: all source files including test files (Appendix A.5).
- Violation: `line_count > max_source_lines` (1,000). Finding `MNT-005.long-file` with the
  line count.
- Inconclusive: no violation, and traversal incomplete or a source file was not read.
- Recommendation: "Split very long source files into smaller, cohesive modules."

**MNT-006 - Static type checking configured** (1, presence, heuristic)
- Pass: a root file of Appendix A.15 exists; or `pyproject.toml` contains a table
  `tool.mypy`, `tool.pyright`, `tool.basedpyright` or `tool.ty`; or `setup.cfg` contains
  section `mypy`; or a statically typed language manifest exists (`go.mod`, `Cargo.toml`,
  `pom.xml`, `build.gradle`, `build.gradle.kts`, `Package.swift`, or a root `*.csproj`,
  `*.fsproj`, `*.sln`).
- Inconclusive: no passing evidence and a relevant file is malformed, unreadable or a link.
- Recommendation: "Enable a static type checker (for example mypy or Pyright for Python, or
  TypeScript's strict mode) and run it in CI."

### 7.5 Heading Extraction (DOC-003, DOC-004)

Applied to the decoded primary README, line by line:

- Lines inside fenced code blocks are ignored. The opening marker starts with at most
  three spaces and uses at least three backticks or tildes. A closing marker uses the
  same character at least as many times and may have trailing whitespace.
- ATX heading: `^ {0,3}#{1,6}[ \t]+(.+?)[ \t#]*$`.
- Setext/reStructuredText heading: a non-blank line immediately followed by a line of three
  or more repetitions of one character from `= - ~ ^ * + # " ' \`` and nothing else
  (trailing whitespace allowed).
- AsciiDoc heading: `^={1,6}[ \t]+(.+)$`. Org heading: `^\*+[ \t]+(.+)$`.
- HTML heading on a single line: `<h[1-6][^>]*>(.*?)</h[1-6]>` (case-insensitive).
- Heading texts are matched case-insensitively against the rule's pattern.

### 7.6 CI Files and Line Handling

- CI files are the files matched by Appendix A.9.
- A *non-comment line* is a line whose first non-whitespace character is not `#` (YAML,
  shell) and does not start with `//` (Jenkinsfile). Inline comments are not stripped.
- Patterns are applied per line with `re.IGNORECASE` unless stated otherwise. YAML structure
  (job boundaries, conditions, anchors) is not interpreted; this is a documented limitation.
  The `uses:` detector finds the full token up to the first quote, whitespace or `#`.
  Indentation and token length are bounded by the file read limit. A Docker digest is
  compliant when the reference ends with `@sha256:` and exactly 64 lowercase hex digits.

---

## 8. CLI Contract

### 8.1 Synopsis

```
repoaudit [-h] [--version] {scan} ...
repoaudit scan [-h] [--format {text,json,markdown}] [--output FILE] [--fail-under SCORE] PATH
python -m repoaudit ...   (identical behavior)
```

| Option | Description | Default |
|---|---|---|
| `PATH` | Directory to audit. | required |
| `--format` | Report format: `text`, `json` or `markdown`. | `text` |
| `--output FILE` | Write the report to `FILE` instead of standard output. | stdout |
| `--fail-under SCORE` | Exit with code 1 if the score is below `SCORE` (Section 6.5). | none |
| `--version` | Print `repoaudit 0.1.0` and exit 0. | |
| `-h`, `--help` | Print help and exit 0. | |

Long options must be spelled in full (`allow_abbrev=False`), so the accepted command line
cannot change when options are added. Help output contains no ANSI color sequences.

### 8.2 Exit Codes

| Code | Condition |
|---|---|
| 0 | The audit completed and either no threshold was given or `score >= threshold`. Also `--help` and `--version`. |
| 1 | The audit completed and `score < threshold`. The report is still written. |
| 2 | Invalid input or operational failure, including invalid arguments or paths, an unlistable root, report-output failure, interrupt or a defect. Failures before file publication leave an existing destination intact. |

A valid incomplete audit delivers its report and uses the same threshold comparison as
a complete audit. The lower score remains the sum of passed weights. Invariant I4 is an
audit assertion. An outcome violating I4 is a defect and cannot reach the renderers.
If report delivery fails, exit 2 takes precedence over any threshold result.

### 8.3 Output Rules

- Reports use UTF-8 without BOM, LF and exactly one trailing newline. Standard output
  receives those bytes directly where a binary stream is available. Text-only redirects
  receive the corresponding Unicode text. A stdout failure returns `output_write_failed`.
  Bytes already accepted by a stream cannot be recalled.
- `--output` leaves stdout empty. The writer exclusively creates a temporary file in the
  verified destination directory. It writes the full UTF-8 payload and closes the unbuffered
  descriptor before publishing with `os.replace`. Publication atomically changes the visible
  destination on filesystems that support the operation. It does not ensure crash durability.
  Failures before publication preserve the existing destination. Cleanup removes the staging
  name when it can still verify its identity and directory (L17).
- `--output` MUST NOT resolve to a location inside the scanned root: writing there would
  modify the scanned repository. The check resolves both paths with `os.path.realpath` and
  rejects the output if either (a) the normalized (`os.path.normcase`) root is a path prefix
  of the normalized output path (`os.path.commonpath`), or (b) the identity
  `(st_dev, st_ino)` of the output's parent directory or any of its ancestors equals the
  identity of the root. Check (b) covers case-insensitive file systems on macOS and
  directories reachable through several paths (for example bind mounts). Such a request
  fails with exit code 2 and error code `output_inside_root` before scanning starts.
- `--output` requires an existing parent directory (`output_parent_missing`) and either a
  missing destination or an existing regular file (`output_is_directory` for directories).
  The destination's resolved path is used. Supported symbolic-link and junction aliases are
  resolved during validation. Offline entries, unsupported reparse points, special files and
  Windows device or alternate-stream names are rejected as `output_not_accessible`.
- The writer checks the resolved destination, ancestor and destination identities again before
  temporary creation and before publication. POSIX systems with directory-descriptor support
  anchor staging, cleanup and replacement to the validated output directory descriptor. Windows
  uses checked paths for these operations and retains the race described by L17. Publication
  replaces a directory entry. An existing external hard link to a scanned file can lose that
  external name without changing the contents of the scanned file. The published file is a
  new file created with mode `0600` (before the process umask on POSIX); the previous
  destination's permissions, owner and extended attributes are not carried over.

### 8.4 Standard Error

Standard error carries only diagnostics for humans, prefixed with `repoaudit: `:

- `error: <code>: <message>` for exit code 2, where `<code>` is a stable error code from the
  table below (no traceback; internal errors print
  `error: internal_error: unexpected <ExceptionType>; please report this as a bug`).
  Argument-syntax errors are preceded by the usage line;
- `warning: scan incomplete (<reasons>); score is a lower bound` when `scan.complete` is
  false;
- `score <score> is below threshold <threshold>` for exit code 1.

Messages never contain file content or secret values. Paths in messages use display form.

| Error code | Condition |
|---|---|
| `invalid_argument` | Command-line syntax error reported by the argument parser |
| `invalid_threshold` | `--fail-under` value violates Section 6.5 |
| `path_not_found` | `PATH` does not exist |
| `path_not_directory` | `PATH` is not a directory |
| `path_not_accessible` | `PATH` cannot be resolved, inspected or listed |
| `output_inside_root` | `--output` resolves inside the scanned root |
| `output_is_directory` | `--output` names an existing directory |
| `output_parent_missing` | The parent directory of `--output` does not exist or is not a directory |
| `output_not_accessible` | The output location cannot be safely resolved or inspected, or its type is unsupported |
| `output_write_failed` | Report encoding, stream output, destination revalidation or file publication failed |
| `not_implemented` | Reserved for compatibility with earlier development builds |
| `unsupported_platform` | A POSIX platform lacks the descriptor-relative primitives required by Section 5.11 |
| `interrupted` | The run was interrupted (for example Ctrl+C) |
| `internal_error` | Unexpected exception (a defect in RepoAudit) |

Error codes are part of the CLI contract: a code is never renamed or reused.

### 8.5 Examples

```
repoaudit scan .                                         # text report on standard output
repoaudit scan path/to/repo --format json                # JSON report on standard output
repoaudit scan . --format markdown --output ../repoaudit-report.md
repoaudit scan path/to/repo --format json --output reports/repo.json
repoaudit scan . --fail-under 80                         # exit 1 if the score is below 80
repoaudit scan . --format json > ../report.json          # shell redirection outside the root
```

The third and fourth examples write outside the scanned directory (in the second case,
`reports/` is assumed to be outside `path/to/repo`). The following is rejected with exit
code 2 and error code `output_inside_root`, because the report would be written into the
repository being audited:

```
repoaudit scan . --output report.md
```

Shell redirection is performed by the shell, not by RepoAudit; redirecting into the scanned
directory modifies it and is the user's responsibility.

### 8.6 Development Builds

The Phase 4 development build implements public scan execution and reporting. Phase 3
and earlier development builds returned exit 2 and `not_implemented` after validation.
Publication remains subject to the release gates in Section 11.4.

---

## 9. Report Contents and Schemas

### 9.1 Required Contents

Every format contains: tool name and version; target name; total score, maximum,
inconclusive points and upper bound; threshold and threshold result (when given); scan
completeness and reasons, report schema version and inspection statistics. Each format
also contains category scores, every rule result (ID, title, weight, status, basis, points,
summary and evidence), findings, prioritized recommendations, limitations and the disclaimer.
Reports exclude timestamps, durations, host and user names, absolute paths and environment
details.

### 9.2 JSON Schema (version 1.0)

Top-level object, keys in exactly this order (all keys always present; `null` where stated):

| Key | Type | Description |
|---|---|---|
| `schema_version` | string | `"1.0"` |
| `tool` | object | `{"name": "repoaudit", "version": "0.1.0"}` |
| `target` | object | `{"name": string, "vcs": "git" \| null}` |
| `summary` | object | see below |
| `scan` | object | see below |
| `categories` | array | one object per category, catalog order |
| `rules` | array | one object per rule, catalog order |
| `findings` | array | ordered per Section 9.5 |
| `recommendations` | array | ordered per Section 9.5 |
| `limitations` | array of string | static limitations followed by scan-specific ones |
| `disclaimer` | string | Section 9.6 |

`summary`: `score` (int), `max_score` (int, 100), `inconclusive_points` (int),
`score_upper_bound` (int), `threshold` (number or null), `threshold_met` (bool or null),
`scan_complete` (bool), `rules_total`, `rules_passed`, `rules_failed`,
`rules_inconclusive` (int).

`scan`: `complete` (bool), `incomplete_reasons` (array of reason codes), `statistics`
(`directories_listed`, `files_seen`, `files_read`, `bytes_read`, `binary_files`,
`links_skipped`, `special_files_skipped`, `directories_excluded`; all int), `limits`
(object with every Section 5.7 limit, int), `excluded` (array of `{"path", "group"}`),
`skipped` (array of `{"path", "reason", "detail"}`; `detail` string or null), `skipped_total`
(int), `diagnostics` (array of `{"code", "path", "detail"}`). For parser diagnostics,
`detail` carries the parser label, followed by ` (line N)` when a line is available.

Category object: `id`, `title`, `score`, `max_points`, `inconclusive_points`,
`rules_passed`, `rules_failed`, `rules_inconclusive`.

Rule object: `id`, `category`, `title`, `weight`, `status`, `basis`, `points`,
`archetype`, `confidence`, `prerequisite` (string or null), `summary`, `evidence` (array of string),
`inconclusive_reasons` (array of string), `recommendation` (string or null; null when
`status` is `pass`).

Finding object: `id` (`F0001`, `F0002`, ... assigned after ordering), `rule_id`, `code`,
`severity`, `confidence`, `path` (string or null), `line` (int or null), `message`.

Recommendation object: `rule_id`, `status` (`fail` or `inconclusive`), `points_available`
(int, equal to the weight), `text`.

Serialization: `json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)` on
ordered dictionaries built by `serialize.py`, followed by a single `\n`. Floats appear only
in `threshold` and are serialized by `repr` (Python shortest round-trip). A JSON Schema file
(`docs/report.schema.json`, draft 2020-12) is delivered in Phase 4 and validated by tests:
a standard-library structural validator that refuses unknown keywords, and (since
Phase 5B.1) the development-only `jsonschema` `Draft202012Validator`, which checks the
schema against the draft 2020-12 meta-schema and validates the golden and CLI reports
(T-RPT-011). Semantic consistency (totals, ordering, completeness) is outside JSON Schema
and is verified by the report-content tests.

### 9.3 Text Format

Plain ASCII template text (user-derived strings may contain non-ASCII characters after
sanitization). Layout, in order:

```
RepoAudit 0.1.0 - repository hygiene report
Target: <name>
Score: <score>/100 (inconclusive: <n> points, upper bound <u>)
Threshold: <t> (met|not met)                     [only with --fail-under]
Scan: complete | INCOMPLETE (<reasons>)

Categories
  Documentation            14/20
  ...

Rules
  PASS  DOC-001  README file present at root                     4/4
  FAIL  DOC-006  Changelog present                               0/2
  ????  SEC-002  No potential secrets detected                   0/8
        <summary>
  ...

Findings
  [high] SEC-002 src/settings.py:12 Potential AWS access key ID (heuristic; value redacted)
  ...

Recommendations
  1. [SEC-002, 8 points] <text>
  ...

Scan details
  <statistics, exclusions count, skipped entries (bounded), diagnostics>

Limitations
  - <text>

Disclaimer
  <text>
```

Exact spacing is fixed by golden-file tests in Phase 4. No ANSI color is emitted.

### 9.4 Markdown Format

GitHub-flavored Markdown: an `#` title, a summary table, a category table, a rule table,
a findings table, a numbered recommendation list, scan details, limitations and the
disclaimer. Every user-derived string is first converted to a display string (Section 5.9)
and then Markdown-escaped: `\`, `` ` ``, `*`, `_`, `{`, `}`, `[`, `]`, `(`, `)`, `#`, `+`,
`-`, `.`, `!`, `$`, `|`, `~`, `<`, `>` and `&` are backslash-escaped or entity-encoded
(`$` prevents math rendering of names by GitHub).
Colons and at signs are entity-encoded in table cells and other dynamic text to
prevent bare autolinks and mentions. Dynamic strings stay outside code spans and fences.

### 9.5 Ordering

- Categories and rules: catalog order.
- Findings: by category order, rule catalog order, path sort key (null first), line (null
  first), code; then numbered `F0001...`.
- Recommendations: by `points_available` descending, then catalog order.
- Exclusions, skips and diagnostics: by path sort key. Tied skips use Section 5.10 reason
  order and tied diagnostics use code order. Keep the first `max_listed_skips` skips and
  retain the full count and completeness reasons.
- Evidence items: by path sort key, or by the order defined in the rule.

### 9.6 Disclaimer and Static Limitations

Disclaimer (verbatim in all formats):

> This score reflects conformance to RepoAudit's documented hygiene rules only. It is not a
> measure of software quality, correctness or security. Security-related results are
> heuristic signals, not verified vulnerabilities; a passing result does not prove the
> absence of secrets or vulnerabilities.

Every report includes short forms of L1-L8 and L16 of Section 12. An incomplete report
also explains that unavailable evidence leaves its score as a lower bound.

---

## 10. Secret Detection

Patterns are compiled as `bytes` regular expressions. Variable-length repeats apply to
single-character classes. Optional groups and alternatives contain fixed literals, and
the lookarounds inspect one byte.
Candidate checks are bounded by these widths. The analyzer counts every match while
collecting only a bounded set of candidate locations per file. Tests exercise repeated
near-prefixes, overlong near misses and dense matches at the default file-size limit.

| Pattern ID | Description | Regular expression (bytes) |
|---|---|---|
| `aws-access-key-id` | AWS access key ID | `(?<![A-Z0-9])(?:AKIA\|ASIA\|ABIA\|ACCA)[A-Z0-9]{16}(?![A-Z0-9])` |
| `github-token` | GitHub classic or app token | `(?<![A-Za-z0-9_])gh[pousr]_[A-Za-z0-9]{36,251}(?![A-Za-z0-9_])` |
| `github-fine-grained-token` | GitHub fine-grained token | `(?<![A-Za-z0-9_])github_pat_[A-Za-z0-9_]{80,251}(?![A-Za-z0-9_])` |
| `gitlab-token` | GitLab personal access token | `(?<![A-Za-z0-9_])glpat-[A-Za-z0-9_-]{20,251}(?![A-Za-z0-9_-])` |
| `slack-token` | Slack token | `(?<![A-Za-z0-9])xox[abposr]-[A-Za-z0-9-]{10,251}` |
| `slack-webhook` | Slack incoming webhook URL | `https://hooks\.slack\.com/services/T[A-Z0-9]{8,12}/B[A-Z0-9]{8,12}/[A-Za-z0-9]{20,32}` |
| `stripe-live-key` | Stripe live secret or restricted key | `(?<![A-Za-z0-9])(?:sk\|rk)_live_[A-Za-z0-9]{20,251}` |
| `google-api-key` | Google API key | `(?<![A-Za-z0-9_-])AIza[0-9A-Za-z_-]{35}(?![A-Za-z0-9_-])` |
| `npm-token` | npm access token | `(?<![A-Za-z0-9_])npm_[A-Za-z0-9]{36}(?![A-Za-z0-9_])` |
| `pypi-token` | PyPI API token | `pypi-AgEIcHlwaS5vcmc[A-Za-z0-9_-]{50,1000}` |
| `anthropic-api-key` | Anthropic API key | `(?<![A-Za-z0-9_-])sk-ant-[A-Za-z0-9_-]{32,251}` |
| `openai-api-key` | OpenAI project or service key | `(?<![A-Za-z0-9_-])sk-(?:proj\|svcacct\|admin)-[A-Za-z0-9_-]{20,251}` |
| `private-key-block` | PEM/OpenSSH/PGP private key header | `-----BEGIN (?:RSA \|DSA \|EC \|OPENSSH \|ENCRYPTED \|PGP )?PRIVATE KEY(?: BLOCK)?-----` |

(`\|` denotes a literal alternation bar escaped for this table.)

Rules:

- Allowlist: AWS key IDs ending in `EXAMPLE` (documentation placeholders) are ignored.
- A hit records only the pattern ID and 1-based line number. The matcher compares the
  AWS allowlist suffix in place and never extracts a matched token. Opaque input buffers
  can be retained temporarily for other content rules. The audit outcome contains no
  buffers, decoded text or parser input.
- RepoAudit's own repository MUST NOT contain literal strings that match these patterns:
  tests construct synthetic secrets at run time from fragments.
- Generic "password = ..." assignments and entropy-based detection are deliberately excluded
  in 0.1.0 because of their false-positive rate.

---

## 11. Security, Determinism and Portability Requirements

### 11.1 Security

- S1. No execution of repository content: no `subprocess`, `os.system`, `os.exec*`,
  `os.spawn*`, `os.startfile`, `importlib` of repository paths, `eval`/`exec`, `pickle`,
  `shelve`, `marshal` or `ctypes` in `src/` (enforced by an AST-based test).
- S2. No network: no `socket`, `urllib.request`, `http.client`, `ssl`, `ftplib`, `smtplib`
  imports in `src/` (AST test) and a runtime test that fails on any socket creation.
- S3. No writes inside the scanned root; read-only open flags; no `__pycache__` creation in
  the target (RepoAudit never imports from it). Verified by a before/after tree snapshot.
- S4. Link safety per Sections 5.2 and 5.4.
- S5. Bounded resources per Section 5.7; linear-time patterns per Section 10.
- S6. Untrusted names are escaped per Sections 5.9 and 9.4; no repository content other than
  names is copied into reports.
- S7. Secret redaction per Section 10.
- S8. Error messages use errno symbolic names, never localized OS messages or file content.
  Where several names share a value (for example `ELOOP` and the Windows Winsock alias
  `WSAELOOP`), the lexicographically smallest name without the `WSA` prefix is used, so the
  name is the same on every platform.

### 11.2 Determinism

- D1. Traversal, read scheduling, rule evaluation, finding numbering and serialization are
  fully ordered by the keys in Sections 5.2, 5.5 and 9.5; no set or dictionary iteration
  order influences output.
- D2. Reports contain no timestamps, durations, absolute paths, host or user names.
- D3. Output bytes do not depend on `PYTHONHASHSEED`, locale, console code page, platform
  newline convention, file creation order, modification times or the parent directory of
  the root.
- D4. Limits are fixed constants (Section 5.7); no wall-clock limits.
- D5. Byte-identical inputs produce byte-identical reports on Windows, Linux and macOS.
  Inputs that differ only by line-ending conversion (for example Git `core.autocrlf`) yield
  identical rule results but may differ in `scan.statistics.bytes_read`.

### 11.3 Portability

- P1. Path handling uses `os.scandir`, `os.fspath` and `RelPath`; never string
  concatenation with platform separators in reports.
- P2. Junctions and reparse points are handled on Windows (Section 5.2); `O_NOFOLLOW` and
  `O_NONBLOCK` are used where available.
- P3. Tests that require symbolic-link privileges are skipped with an explicit reason when
  the platform denies them (the Phase 0 Windows environment cannot create symbolic links
  without Developer Mode); Windows junction tests do not require privileges.
- P4. Repository files that are compared byte-for-byte (golden reports) are protected by
  `.gitattributes` (`eol=lf`).
- P5. The CI workflow (`.github/workflows/ci.yml`) runs the full suite, Ruff, the
  dependency check and the CLI smoke tests on `ubuntu-26.04` (x64), `windows-2025` (x64)
  and `macos-26` (arm64), each with uv-managed CPython 3.12, 3.13 and 3.14 and the locked
  environment (T-XPL-001). The workflow is read-only (`contents: read`), persists no
  credentials, pins every action to a full commit SHA and uploads only test reports and
  synthetic smoke-test summaries (T-XPL-004).
- P6. Expected capability skips. A skip is legitimate only through a capability probe of
  `tests/helpers/fs_caps.py`, with its reason printed (`pytest -rs`). Expected on hosted
  runners: Windows skips the T-RG-001 tests (no descriptor-relative primitives), FIFO
  tests, permission-denial tests (administrator and ACL semantics), names that NTFS
  rejects, the real case-collision test and, without the symbolic-link privilege, the
  symbolic-link tests. Linux and macOS skip the junction and offline-attribute tests
  (Windows-only); Linux skips the different-letter-case output test (case-sensitive file
  system); macOS (case-insensitive, normalization-insensitive APFS) skips the real case
  and NFC collision tests and names that are not valid UTF-8. No T-RG-001 test may skip
  on Linux or macOS.

### 11.4 Release Gates

The following conditions MUST be met before any version is published (tagged, released or
uploaded to a package index). They are mandatory, not optional enhancements.

- RG-1. **POSIX descriptor-relative file-system access.** On POSIX platforms that provide
  them, traversal and reads use descriptor-relative primitives (`os.open` with `dir_fd`,
  `os.scandir` on a directory descriptor, `os.stat(..., dir_fd=..., follow_symlinks=False)`)
  starting from a descriptor of the validated root, with `O_NOFOLLOW` (and `O_DIRECTORY`
  for directories) on every component, so that a replaced ancestor directory cannot
  redirect a read. This was conditionally deferred at the Phase 2 gate (Appendix D.2,
  change 9). Phase 5A implemented it (Section 5.11); POSIX platforms without these
  primitives are refused rather than scanned with weaker access. The gate is satisfied
  only when T-RG-001 has run on Linux and macOS.
- RG-2. **Cross-platform verification.** The full test suite, including the symbolic-link,
  FIFO and permission tests that are skipped on the Windows reference machine, passes on
  Linux and macOS in addition to Windows, and the RG-1 implementation is exercised there.
- RG-3. The Windows residual race (Limitations L9 and L14) remains documented; no
  release claims race-free or sandbox-grade isolation.

Enforcement (Phase 5B.1). On Linux and macOS the CI workflow runs
`tests/acceptance/test_posix_access.py` as a separate, time-bounded step and
`.github/scripts/ci_evidence.py` fails the job unless every listed T-RG-001 test was
collected exactly once and passed; a skip, a missing or duplicated test or a test added to
the module without being listed fails it. A JUnit report is accepted only if it was written,
and its run started, after a time recorded immediately before that pytest run (any earlier
report is deleted first) and if its totals equal its test cases, so a stale, truncated or
edited report fails the gate (T-XPL-005). The gate runs even when pytest fails, so its
summary is always part of the evidence. The tests themselves assert that the platform's built-in primitives are
in use and that descriptor-relative mode is selected. A job running as a privileged user,
for which the permission probe skips, therefore fails rather than passes. RG-1 and RG-2
are satisfied only by a successful run of all nine matrix jobs, recorded with its commit
SHA, run identity and JUnit reports; local inspection of the workflow is not evidence.

Status (Phase 5B.2, accepted). Commit `f422ae831c33dccab880c39453a4d9ef513e5efd`, workflow
run 48995572010 (push, attempt 1): all nine jobs succeeded on Ubuntu 26.04 x86_64,
Windows Server 2025 x64 and macOS 26 arm64 with CPython 3.12, 3.13 and 3.14. The full
suite reported 1,659 passed and 13 skipped per Linux job, 1,657 passed and 15 skipped per
macOS job and 1,652 passed and 20 skipped per Windows job, with no failures; every skip
came from a capability probe (Section 11.3). All 54 mandatory T-RG-001 executions (nine
tests on six configurations) passed. RG-1 and RG-2 are therefore verified for that commit
and that matrix; RG-3 is retained. A later commit, including a release candidate, is
verified only by its own successful run of the same workflow.

Status (Phase 6A, accepted). The released commit
`36ebfaf53d63661cc764e18246e98132986dd16c` (tag `v0.1.0`) passed workflow run 49022470347
(push, attempt 1): the build job and all nine matrix jobs succeeded on the same images and
interpreters, all 54 mandatory T-RG-001 executions passed and the installed-distribution
tests passed on all nine configurations. RG-1 and RG-2 are verified for the released
commit; RG-3 is retained. This finite verification
covers the tested systems, interpreters and test cases; it does not establish isolation
on other file systems or against concurrent adversarial modification (L9, L14, L17).

### 11.5 Distribution Verification

The sdist and the wheel are built once, on Linux, by `uv build` in an isolated build
environment with the backend pinned by version and hash (`--build-constraints
.github/build-constraints.txt --require-hashes`); the wheel is built from the sdist.
T-PKG-001 checks both archives: file names, core metadata (version 0.1.0, `MIT` license
expression, `Requires-Python >=3.12`, no `Requires-Dist`), that the wheel holds exactly the
`repoaudit` package with `py.typed`, the license file and the console entry point, that the
sdist holds only the build inputs and package sources, the wheel `RECORD` hashes, and that
no member contains a secret-pattern match or a path of the build machine. T-PKG-002 installs
the wheel with the bundled `pip` into a fresh virtual environment without development tools
and runs the installed console script and module outside the source tree: version, help,
all three formats, threshold exit codes 0 and 1, operational exit code 2 and `--output`.
The tests read the distributions from `REPOAUDIT_DIST_DIR`; without it they skip, unless
`REPOAUDIT_REQUIRE_DIST=1`, which CI sets so that every matrix job must pass them.

Reproducibility. With `SOURCE_DATE_EPOCH` set (CI uses the commit time) the wheel is
byte-for-byte reproducible. The sdist is reproducible in its member names and contents,
but not byte-for-byte: setuptools records the build time in the gzip header and in the
generated members (`PKG-INFO`, `setup.cfg`, the `egg-info` files and directories). Builds on
Windows write the metadata files with CRLF line endings, so release artifacts are built on
Linux. Nothing is published by the workflow.

---

## 12. Limitations

- L1. Heuristic rules can produce false positives and false negatives; keyword-based rules
  can be satisfied by superficial content.
- L2. The secret detector covers only the patterns in Section 10; absence of findings is
  not proof of absence of secrets.
- L3. RepoAudit inspects the file system, not the Git index or history: untracked and
  ignored local files (for example a local `.env`) are evaluated, and secrets removed from
  the working tree but present in history are not detected. Scanning a fresh clone gives
  the most representative result.
- L4. YAML and other CI formats are not parsed; CI rules use line-based patterns and analyze
  action pinning only for GitHub-Actions-style `uses:` references.
- L5. Exclusions are by directory name and may exclude legitimate source directories (for
  example `build/` or `vendor/`).
- L6. Recognized file names and test conventions cover common ecosystems (Appendix A);
  projects using other conventions may receive lower scores.
- L7. Links are never followed; content reachable only through links is not evaluated.
- L8. Binary files are outside content rules. Unsupported encodings provide raw-byte
  secret matching and line counts. They cannot provide decoded text or parsed evidence.
- L9. On Windows, a file swapped for a link during the read itself cannot be fully excluded
  (no `O_NOFOLLOW`); identity checks reduce but do not eliminate this race, and opening a
  redirected path may touch an out-of-tree file before the identity check rejects it. On
  POSIX the descriptor-relative mode (Section 5.11) opens every component with
  `O_NOFOLLOW`, so a substituted link is refused; the remaining POSIX races are listed in
  Section 5.4.
- L10. Hard links are indistinguishable from regular files and are read as such.
- L11. Reading files may update access times on file systems that track them; file contents
  and metadata are otherwise unchanged.
- L12. No timeouts apply to slow file systems (for example network mounts); limits are
  size- and count-based.
- L13. Windows non-link reparse points (for example deduplicated or cloud files) and offline
  files are never read; their presence makes the scan incomplete.
- L14. Traversal and reads are not atomic with respect to concurrent modification of the
  scanned tree. On Windows they are path-based; on POSIX they are descriptor-relative
  (Section 5.11). Changes that persist are detected and recorded as
  `changed_during_scan`; changes that are reverted between two checks, or that keep
  identity, size and modification time, are not detected. A precisely timed swap of an
  ancestor directory can redirect an `open`; such a file is read only if it carries the
  identity, size and modification time recorded for the in-tree file. Auditing a tree that
  an adversary modifies concurrently is outside the supported use. The POSIX code paths
  (`O_NOFOLLOW`, FIFOs, permission denial) cannot be exercised on the Windows reference
  machine; capability-probed tests exercise them in CI on Linux and macOS, where they
  passed together with the descriptor-relative implementation (Sections 5.11 and 11.4).
- L15. Paths longer than the platform limit (on Windows without long-path support, 260
  characters) cannot be listed or opened; the resulting `OSError` is recorded as a gap.
- L16. Secret redaction covers matched values only. Repository-controlled names (file and
  directory names) appear in findings and evidence in display form (Section 5.9) and are
  not redacted: a secret embedded in a file name would be disclosed. Finding locations
  (path and line) and counts (for example the number of non-whitespace characters of a
  README) are disclosed by design.
- L17. External output validation and cleanup check path and identity at specific times.
  On Windows and platforms without directory-relative output operations, a precisely
  timed parent replacement between validation and a path-based operation can redirect
  staging or publication. A POSIX directory descriptor anchors operations to one directory
  object, which could still be moved relative to the scanned root. Concurrent adversarial
  mutation of the destination directory is outside supported use. Cleanup can leave a
  staging file if the writer cannot safely reidentify it, for example after its parent
  moves. Atomic visibility of `os.replace` is distinct from persistence after a crash.
- L18. CI-005 is a presence heuristic: any build or release pattern of Appendix B.5 earns
  the credit, including `actions/upload-artifact`, which a workflow may use only for test
  results. The rule does not establish that distributable artifacts are built or
  released. The rule is frozen for 0.1.0; a refinement would be a catalog change
  (AGENTS.md, Rule Catalog Change Control).

---

## Appendix A. Recognized Names

All matching is case-insensitive (Section 5.9). `*` matches any sequence of characters
within one name component.

- **A.1 Documentation extensions:** `md`, `markdown`, `rst`, `txt`, `adoc`, `asciidoc`,
  `org`.
- **A.2 License files:** `license`, `licence`, `copying`, `unlicense`, each optionally with
  extension `md`, `txt` or `rst`; and names starting with `license-` or `licence-` (for
  example `LICENSE-MIT`).
- **A.3 Changelog stems:** `changelog`, `changes`, `history`, `news`, `releases`,
  `release-notes`, `release_notes`; with an A.1 extension or none.
- **A.4 Manifests:** `pyproject.toml`, `setup.py`, `setup.cfg`, `package.json`,
  `deno.json`, `deno.jsonc`, `Cargo.toml`, `go.mod`, `pom.xml`, `build.gradle`,
  `build.gradle.kts`, `settings.gradle`, `settings.gradle.kts`, `Gemfile`, `*.gemspec`,
  `composer.json`, `mix.exs`, `Package.swift`, `pubspec.yaml`, `CMakeLists.txt`,
  `meson.build`, `Makefile.PL`, `DESCRIPTION` (R), `Project.toml` (Julia), `*.cabal`,
  `stack.yaml`, `dune-project`, `*.csproj`, `*.fsproj`, `*.vbproj`, `*.sln`,
  `Directory.Build.props`, `build.sbt`, `rebar.config`, `flake.nix`.
- **A.5 Source extensions:** `py`, `pyi`, `js`, `jsx`, `mjs`, `cjs`, `ts`, `tsx`, `mts`,
  `cts`, `vue`, `svelte`, `go`, `rs`, `java`, `kt`, `kts`, `scala`, `groovy`, `rb`, `php`,
  `cs`, `fs`, `vb`, `c`, `h`, `cc`, `cpp`, `cxx`, `hpp`, `hh`, `hxx`, `m`, `mm`, `swift`,
  `dart`, `lua`, `pl`, `pm`, `r`, `jl`, `ex`, `exs`, `erl`, `hrl`, `hs`, `ml`, `mli`, `clj`,
  `cljs`, `elm`, `zig`, `nim`, `sh`, `bash`, `zsh`, `ps1`, `psm1`. Files ending in `.min.js`
  or `.min.css` are not source files.
- **A.6 Test files:** a source file (A.5) is a test file if any directory component of its
  path is `test`, `tests`, `spec`, `specs`, `__tests__`, `testing` or `e2e`, or if its name
  matches `test_*.py`, `*_test.py`, `*_test.go`, `*.test.<js-ext>`, `*.spec.<js-ext>`
  (`<js-ext>` in `js jsx mjs cjs ts tsx mts cts`), `*Test.java`, `*Tests.java`, `*IT.java`,
  `*Test.kt`, `*Tests.kt`, `*Test.cs`, `*Tests.cs`, `*_spec.rb`, `*_test.rb`, `test_*.rb`,
  `*Test.php`, `*_test.exs`, `*Tests.swift`, `*_test.dart`. `conftest.py` and `__init__.py`
  inside test directories count as test files.
- **A.7 Test configuration files:** `pytest.ini`, `tox.ini`, `noxfile.py`, `conftest.py`
  (root or `tests/`), `jest.config.*`, `vitest.config.*`, `vitest.workspace.*`,
  `karma.conf.*`, `.mocharc*`, `ava.config.*`, `playwright.config.*`, `cypress.config.*`,
  `phpunit.xml`, `phpunit.xml.dist`, `.rspec`, `CTestTestfile.cmake`. Coverage-only files
  (A.8) are not test runner configuration.
- **A.8 Coverage configuration files:** `.coveragerc`, `codecov.yml`, `.codecov.yml`
  (root or `.github/`), `.nycrc`, `.nycrc.json`, `.nycrc.yml`, `.nycrc.yaml`, `.c8rc`,
  `.c8rc.json`, `tarpaulin.toml`, `.tarpaulin.toml`.
- **A.9 CI files:** `.github/workflows/*.yml|*.yaml` (direct children), `.gitea/workflows/*.yml|*.yaml`,
  `.forgejo/workflows/*.yml|*.yaml`, `.gitlab-ci.yml`, `azure-pipelines.yml`,
  `azure-pipelines.yaml`, `.azure-pipelines/*.yml|*.yaml`, `.circleci/config.yml`,
  `.circleci/config.yaml`, `.travis.yml`, `Jenkinsfile`, `bitbucket-pipelines.yml`,
  `.drone.yml`, `.woodpecker.yml`, `.woodpecker.yaml`, `.woodpecker/*.yml|*.yaml`,
  `.buildkite/pipeline.yml`, `.buildkite/pipeline.yaml`, `appveyor.yml`, `.appveyor.yml`,
  `.cirrus.yml`.
- **A.10 Release configuration files:** `.goreleaser.yml`, `.goreleaser.yaml`, `.releaserc`,
  `.releaserc.json`, `.releaserc.yml`, `.releaserc.yaml`, `release.config.js`,
  `release-please-config.json`, `.release-it.json`.
- **A.11 Sensitive file names:** `.env` and `.env.*` except names ending in `.example`,
  `.sample`, `.template`, `.dist`, `.defaults` or `.tpl`; `*.pem`, `*.key`, `*.p12`,
  `*.pfx`, `*.jks`, `*.keystore`, `*.kdbx`, `*.ppk`, `*.tfstate`, `*.tfstate.backup`;
  `id_rsa`, `id_dsa`, `id_ecdsa`, `id_ed25519`; `.netrc`, `_netrc`, `.pypirc`, `.htpasswd`,
  `.git-credentials`.
- **A.12 Dependency update automation:** `.github/dependabot.yml`, `.github/dependabot.yaml`,
  `renovate.json`, `renovate.json5`, `.renovaterc`, `.renovaterc.json`, `.renovaterc.json5`,
  `.github/renovate.json`, `.github/renovate.json5`, `.gitlab/renovate.json`,
  `.gitlab/renovate.json5`.
- **A.13 Linter and formatter files:** `ruff.toml`, `.ruff.toml`, `.flake8`, `.pylintrc`,
  `pylintrc`, `.isort.cfg`, `.eslintrc`, `.eslintrc.*`, `eslint.config.*`, `.prettierrc`,
  `.prettierrc.*`, `prettier.config.*`, `biome.json`, `biome.jsonc`, `.golangci.yml`,
  `.golangci.yaml`, `.golangci.toml`, `.golangci.json`, `rustfmt.toml`, `.rustfmt.toml`,
  `clippy.toml`, `.clippy.toml`, `.rubocop.yml`, `.clang-format`, `.clang-tidy`,
  `.stylelintrc`, `.stylelintrc.*`, `stylelint.config.*`, `.scalafmt.conf`,
  `.swiftlint.yml`, `.swiftformat`, `detekt.yml`, `.markdownlint.*`, `deno.json`,
  `deno.jsonc`.
- **A.14 Lockfiles:** `poetry.lock`, `uv.lock`, `Pipfile.lock`, `pdm.lock`, `pylock.toml`,
  `pylock.*.toml`, `package-lock.json`, `npm-shrinkwrap.json`, `yarn.lock`,
  `pnpm-lock.yaml`, `bun.lock`, `bun.lockb`, `deno.lock`, `Cargo.lock`, `go.sum`,
  `Gemfile.lock`, `composer.lock`, `mix.lock`, `Package.resolved`, `pubspec.lock`,
  `packages.lock.json`, `gradle.lockfile`, `conda-lock.yml`, `flake.lock`, `Manifest.toml`.
- **A.15 Type checker files:** `mypy.ini`, `.mypy.ini`, `pyrightconfig.json`,
  `tsconfig.json`, `.flowconfig`.

## Appendix B. Line Patterns

All patterns are applied to non-comment lines with `re.IGNORECASE`; `\b` is a word
boundary. Quantifiers are bounded (`{0,200}`) to keep matching linear.

- **B.1 Test commands:** `\bpytest\b`, `\bpython[0-9.]{0,5} -m (pytest|unittest)\b`,
  `\b(tox|nox)\b`, `\b(npm|pnpm|yarn|bun)( run)? test\b`, `\bgo test\b`,
  `\bcargo (test|nextest)\b`, `\bmvnw?\b.{0,200}\b(test|verify)\b`,
  `\bgradlew?\b.{0,200}\b(test|check)\b`, `\bdotnet test\b`, `\bmake (test|check)\b`,
  `\brspec\b`, `\bphpunit\b`, `\bctest\b`, `\bmix test\b`, `\bdeno test\b`,
  `\bswift test\b`, `\bhatch (run )?test\b`, `\bjest\b`, `\bvitest\b`.
- **B.2 Coverage markers:** `--cov\b`, `\bcoverage (run|report|xml|html|json)\b`,
  `\bgo test\b.{0,200}-cover`, `\bcargo (tarpaulin|llvm-cov)\b`, `\b(nyc|c8)\b`,
  `--coverage\b`, `\bcollectCoverage\b`, `\bjacoco\b`, `codecov`, `coveralls`.
- **B.3 Static analysis:** `\bruff\b`, `\bflake8\b`, `\bpylint\b`, `\bmypy\b`,
  `\bpyright\b`, `\bblack\b.{0,200}--check`, `\bisort\b.{0,200}--check`, `\beslint\b`,
  `\bprettier\b.{0,200}--check`, `\btsc\b.{0,200}--noEmit`, `\bbiome (ci|check|lint)\b`,
  `\bgolangci-lint\b`, `\bgo vet\b`, `\bstaticcheck\b`, `\bcargo (clippy|fmt)\b`,
  `\brubocop\b`, `\bshellcheck\b`, `\bhadolint\b`, `\bpre-commit\b`, `\bactionlint\b`,
  `\b(npm|pnpm|yarn|bun)( run)? lint\b`, `\bmake lint\b`, `\bktlint\b`, `\bdetekt\b`,
  `\bspotless`, `\bcheckstyle\b`, `\bdotnet format\b`, `\bclang-tidy\b`, `\bcppcheck\b`,
  `super-linter`, `\bdeno (lint|fmt)\b`, `\bswiftlint\b`.
- **B.4 Pipe to shell:** `\b(curl|wget)\b[^|\n]{0,500}\|\s{0,20}(sudo\s{1,20})?(ba|z|k|da)?sh\b`,
  `\b(curl|wget)\b[^|\n]{0,500}\|\s{0,20}(sudo\s{1,20})?python[0-9.]{0,5}\b`,
  `\b(iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\b[^|\n]{0,500}\|\s{0,20}(iex|Invoke-Expression)\b`,
  `\b(iex|Invoke-Expression)\b\s{0,20}\(\s{0,20}(New-Object\s{1,20}Net\.WebClient|iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\b`.
- **B.5 Build and release:** `\bpython[0-9.]{0,5} -m build\b`, `\buv (build|publish)\b`,
  `\bpoetry (build|publish)\b`, `\bhatch (build|publish)\b`, `\bflit (build|publish)\b`,
  `\btwine upload\b`, `pypa/gh-action-pypi-publish`, `\b(npm|pnpm|yarn|bun) publish\b`,
  `\bcargo (publish|build --release)\b`, `\bgoreleaser\b`, `\bdocker (build|push)\b`,
  `docker/build-push-action`, `softprops/action-gh-release`, `\bgh release\b`,
  `actions/upload-artifact`, `\bsemantic-release\b`, `release-please`,
  `\bmvnw? .{0,200}\b(package|deploy)\b`, `\bgradlew? .{0,200}\b(publish|assemble|build)\b`,
  `\bdotnet (pack|publish)\b`, `\bcibuildwheel\b`, `\bmaturin (build|publish)\b`.

## Appendix C. Finding Codes

Each active code combines the rule ID, a dot and one of the suffixes below. This table
is frozen for Phase 3. `missing` indicates confirmed absence of qualifying evidence.
`prerequisite` indicates a failed prerequisite. `no-subject` marks an empty subject set.
`truncated` carries the count of additional occurrences. The last two use `info` severity.
All codes use the rule's confidence. Other findings use the rule's severity. The
SEC-002 pattern codes name a potential match and carry only the path and line as evidence.
Tests compare the table to the runtime registry and exercise every listed code.

<!-- finding-code-table:begin -->
| Rule ID | Active suffixes | Observation |
|---|---|---|
| DOC-001 | `missing` | Root README absent |
| DOC-002 | `prerequisite`, `too-short` | README prerequisite failed or primary README below the character threshold |
| DOC-003 | `missing`, `prerequisite` | Installation heading or README prerequisite missing |
| DOC-004 | `missing`, `prerequisite` | Usage heading or README prerequisite missing |
| DOC-005 | `missing`, `too-short`, `truncated` | License missing or insufficient decoded content |
| DOC-006 | `missing` | Nonempty changelog absent |
| DOC-007 | `missing` | Nonempty contribution guide absent |
| STR-001 | `missing`, `no-patterns`, `truncated` | Ignore file absent or contains no active pattern lines |
| STR-002 | `missing` | Root manifest absent |
| STR-003 | `missing`, `no-rules`, `truncated` | Attributes file absent or contains no active rule lines |
| STR-004 | `large-file`, `no-subject`, `truncated` | File size exceeds limit or file set is empty |
| STR-005 | `case-collision`, `no-subject`, `reserved-character`, `reserved-name`, `trailing-character`, `truncated` | Nonportable sibling name or empty entry set |
| STR-006 | `cluttered`, `no-subject` | Too many or zero visible root files |
| TST-001 | `missing` | No files match the test conventions |
| TST-002 | `low-ratio` | Test count below the integer ratio requirement |
| TST-003 | `missing` | No qualifying test runner configuration |
| TST-004 | `missing`, `prerequisite` | No test command pattern or failed CI prerequisite |
| TST-005 | `missing` | No coverage marker or configuration |
| CI-001 | `missing` | No nonempty CI file in scope |
| CI-002 | `missing`, `prerequisite` | No static-analysis command pattern or failed CI prerequisite |
| CI-003 | `prerequisite`, `truncated`, `unpinned-action` | Failed CI prerequisite or reference fails the pinning predicate |
| CI-004 | `pipe-to-shell`, `prerequisite`, `truncated` | Pipe-to-shell pattern found or failed CI prerequisite |
| CI-005 | `missing`, `prerequisite` | Build or release evidence absent or failed CI prerequisite |
| SEC-001 | `missing` | No nonempty security policy in scope |
| SEC-002 | `anthropic-api-key`, `aws-access-key-id`, `github-fine-grained-token`, `github-token`, `gitlab-token`, `google-api-key`, `no-subject`, `npm-token`, `openai-api-key`, `private-key-block`, `pypi-token`, `slack-token`, `slack-webhook`, `stripe-live-key`, `truncated` | Potential secret pattern or empty in-scope text set |
| SEC-003 | `no-subject`, `sensitive-file`, `truncated` | Sensitive filename pattern or empty file and link set |
| SEC-004 | `missing`, `prerequisite`, `truncated` | No environment ignore pattern or failed ignore-file prerequisite |
| SEC-005 | `missing` | No nonempty dependency-update configuration |
| MNT-001 | `missing` | Linter or formatter configuration absent |
| MNT-002 | `missing` | Nonempty EditorConfig absent |
| MNT-003 | `missing` | Hook framework configuration absent |
| MNT-004 | `missing` | No nonempty lockfile or qualifying pinned requirements |
| MNT-005 | `long-file`, `no-subject`, `truncated` | Line count exceeds limit or source text set is empty |
| MNT-006 | `missing` | Static type checker evidence absent |
<!-- finding-code-table:end -->

## Appendix D. Specification Change Record

### D.1 Phase 1 Reconciliation

The following changes were made at the start of Phase 1 after a full review of the Phase 0
documents. None of them changes a rule ID, weight, category maximum, status, the scoring
formula, the threshold semantics, a resource-limit value or the prohibition on writing
inside the scanned repository. Classification: *clarification* (no behavioral change),
*correction* (resolves a contradiction or factual error), *strengthening* (stricter
security or correctness), *addition* (new detail within the approved scope).

| # | Section(s) | Change | Class | Justification |
|---|---|---|---|---|
| 1 | 1.3, 6.4 | Defined the meaning of a score of 100, of the lower and upper bound, and of incomplete scans; added invariants I1-I4 | clarification | Requested by the maintainer; prevents the score being read as a quality guarantee |
| 2 | 3, 4.3, 6.1, 6.2, 6.3, 9.2 | Added the `Basis` of each rule result and a permitted status/basis matrix; rule JSON objects gain `basis` and `archetype` | addition | Distinguishes confirmed absence (`evidence_absent`) from evidence that could not be inspected (`evidence_not_inspectable`) in every result, not only in prose |
| 3 | 6.2 | Measurement archetype now uses the rule's own scope instead of the whole traversal | correction | Phase 0 text contradicted STR-006, which depends only on the root listing |
| 4 | 3, 5.2, 5.10, 12 | Only name-surrogate reparse points are links; other reparse points get the new gap reason `unsupported_reparse_point` | strengthening | Phase 0 treated every reparse point as a link with no completeness effect, which could silently drop deduplicated or cloud files from SEC-002 while still allowing a pass |
| 5 | 5.2 | File identity is taken from `os.lstat` | correction | `DirEntry.stat()` reports `st_ino`/`st_dev` as 0 on Windows (verified), which would have disabled the identity check |
| 6 | 5.4, 12 (L9) | Documented that the identity check also detects parent-directory swaps, and the remaining Windows residual risk | clarification | Junction handling review |
| 7 | 5.1 | Root validation uses `realpath(strict=True)` and an open-and-close `scandir` listability check; added error codes | clarification | Makes validation testable without traversal |
| 8 | 5.7 | `ScanLimits` construction constraints | addition | Invalid limit combinations must be impossible to construct |
| 9 | 6.5 | Restricted `--fail-under` syntax to `^[0-9]{1,3}(\.[0-9]{1,6})?$` | clarification | "Finite decimal number" was ambiguous (`1e2`, `+50`, `1_0`, surrounding whitespace are accepted by `float()`); the grammar also prevents values that round across an integer |
| 10 | 7.4 (SEC-002) | Stated the equivalence "no violation and incomplete scan implies inconclusive" | clarification | Supports invariant I4 |
| 11 | 8.1 | `allow_abbrev=False`; no ANSI color in help | clarification | Stable CLI contract; Python 3.14 colors help output by default |
| 12 | 8.3 | Output-inside-root check additionally compares directory identities; output is written to the resolved path | strengthening | Lexical comparison alone misses case-insensitive file systems (macOS) and directories reachable through several paths |
| 13 | 8.4 | Stable error codes and the `error: <code>: <message>` format | addition | Requested by the maintainer ("stable operational error codes") |
| 14 | 8.5 | CLI examples that respect the output-location restriction | addition | Requested by the maintainer |
| 15 | 8.6 | Behavior of `scan` before scanning is implemented | addition | Requested by the maintainer; forbids placeholder results |
| 16 | 2 (TC-3, TC-9) | uv, `uv.lock`, `.python-version` and the PEP 735 `dev` group | addition | Approved by the maintainer for Phase 1 |
| 17 | 4.2, 4.3 | Added `constants.py` and `threshold.py`; `CategorySpec`/`RuleSpec` live in `models.py`; `rules/base.py` deferred to Phase 3; `RuleSpec` gains `archetype` and `evidence`; `Finding.path` is a `RelPath` | addition | Rule metadata must carry evidence requirements; avoids an empty evaluation module in Phase 1; typed paths prevent absolute paths in findings |
| 18 | 12 (L13) | Limitation for non-link reparse points and offline files | addition | Follows from change 4 |
| 19 | 5.9 | Surrogate escapes U+DC80-U+DCFF render as `\xNN` on every platform; other lone surrogates render as `\uXXXX`; hexadecimal digits are uppercase | clarification | Makes the display form platform independent and fully specified |

### D.2 Phase 2 Changes

Made during Phase 2 (filesystem scanner and safe reader). None of them changes a rule ID,
weight, category maximum, status, the scoring formula, the threshold semantics, a
resource-limit value or the CLI contract. Classes as in D.1, plus *re-scope* (work moved
between phases without changing requirements).

| # | Section(s) | Change | Class | Justification |
|---|---|---|---|---|
| 1 | Plan 3, 4 | `analysis.py` (priority scheduling), `secrets.py` and `facts/manifests.py` moved to Phase 3 with T-RD-007, T-RD-008, T-SEC-001, T-SEC-002, T-SEC-004..006; T-RD-002 and T-RD-009 moved to `unit/test_reader.py` | re-scope | The Phase 2 brief forbids secret-pattern evaluation and rule-specific analysis; the read budget and line counting are reader behavior and stay in Phase 2 |
| 2 | 5.2 | Every entry is classified from `os.lstat`; `DirEntry` contributes only a link signal | strengthening | `lstat` identity is required anyway (D.1 #5); one metadata source avoids disagreement between `DirEntry` and `lstat` |
| 3 | 5.2 | Directories are verified (type and identity) before and after listing; listings are all-or-nothing | strengthening | Detects replaced directories; makes limits independent of the order of names returned by the operating system |
| 4 | 5.2, 5.10 | New gap reason `name_collision` for siblings with equal NFC form; `Entry.raw_name` keeps the listed name | addition | Such siblings cannot be represented by distinct `RelPath` values; reading through the NFC name could open the wrong file |
| 5 | 5.2, 5.10 | An `lstat` failure for a listed name is a gap at that name and marks the parent incomplete; `ENOENT`/`ENOTDIR` map to `changed_during_scan` | clarification | Phase 1 text did not define per-entry metadata errors |
| 6 | 5.2 | Offline and non-link reparse entries that are directories are added to `incomplete_directories` | clarification | Their subtrees are uninspected |
| 7 | 5.3 | Exclusion group IDs; `pyvenv.cfg` listings are counted then discarded including their gaps; .NET condition requires a regular file; excluded names on links are links | clarification | Precise, testable semantics; a regression test covers discarded gaps |
| 8 | 5.4 | Reader procedure: eligibility and read-once, budget check first, ancestor and file revalidation before opening, descriptor check, chunked bounded reads, check after reading; files also record `st_size` and `st_mtime_ns` | strengthening | Required by the Phase 2 brief; size and time detect in-place modification that identity alone misses |
| 9 | 5.4, 12 (L9, L14) | Path-based access on all platforms instead of descriptor-relative traversal; residual risks stated explicitly | deviation | `os.supports_dir_fd` is empty on Windows and no POSIX environment was available to test an `openat` implementation; untested security code is not shipped. Descriptor-relative traversal on POSIX is proposed for Phase 5 with Linux CI |
| 10 | 5.4 | Reading reads at most the planned bytes plus one probe byte capped by the remaining budget, instead of `max_file_bytes + 1` | correction | Oversize is decided from the inventory size; the probe byte detects growth, and the cap keeps the total within `max_total_read_bytes` |
| 11 | 5.5, 5.7 | Bytes of rejected reads are charged; refusal is sticky; `max_entries` counts names of discarded listings; at most `max_entries + 1` names are taken | strengthening | Limits must bound work performed, not only retained results |
| 12 | 4.3 | Scan and read models: `Entry`, `Exclusion`, `ScanStatistics`, `Inventory` (holds `ScanRoot`; derived `complete`), `Content`, `FileRead`, `ReadStatistics`, `Classification`, `Encoding`, `Diagnostic`; `EntryKind` gains `offline` and `reparse_point` | addition | Distinguish confirmed presence, exclusion, gaps and mutation in types; content cannot leak through `repr` or serialization |
| 13 | 11.1 (S8) | Platform-independent errno names | correction | Found by a Phase 2 test: on Windows `errno.errorcode` maps `ELOOP` to `WSAELOOP` |
| 14 | 12 (L15) | Long-path limitation | addition | Observed platform constraint |

### D.3 Phase 3 Implementation and Recovery

All 34 rule IDs, weights, category maxima, recognized rule predicates, resource-limit
values and threshold behavior retain the approved contract. The internal pipeline ends
with `AuditOutcome`. The public `scan` command continues to return exit 2 and
`not_implemented` under Section 8.6.

| # | Sections | Change | Class and justification |
|---|---|---|---|
| 1 | 4.1-4.3, 5.5 | Eager shared facts, one analyzer pass through the reader, and an internal outcome containing only report-facing metadata | Implementation detail. Keeps decoded text, raw file buffers, absolute paths and filesystem identities within analysis. |
| 2 | 5.9, 12 (L16) | Escape every non-printable code point and preserve the documented surrogate-byte escape | Strengthening inherited from the initial Phase 3 work. Names remain visible for locating evidence. |
| 3 | 5.4, 5.5, Appendix A | `.git` pointers at any depth stay outside content reads. Priority scheduling uses the documented name and location pairs, including root CI files | Clarification and correction. Aligns the reader with Section 5.3 and reserves the budget for supported locations. |
| 4 | 5.8, 7.4, 9.2 | Retain recognized parser facts and structured diagnostic locations only. TST-005 line evidence from structured files requires a successful parse | Correction. Quoted dotted keys, invalid JSON constants and malformed files containing coverage keywords cannot earn unsupported credit. |
| 5 | 6.7, 7.4 | Enumerate missing evidence by level and scope. Preserve readable case aliases alongside unavailable aliases. Exclude out-of-scope root names from STR-006 and excluded directories from STR-005 | Clarification and correction. Known positive evidence takes precedence and unrelated gaps leave the predicate unchanged. |
| 6 | 7.4, 7.5, 7.6 | Preserve the documented heading and reference predicates for long lines via delimiter scans. Use heuristic language for CI command findings | Correction. Removes implementation-only token and heading length caps and avoids semantic claims about CI. |
| 7 | 5.7, 6.4, 10 | Count all secret and CI matches, retain bounded locations, cap evidence and findings, and report an exact count of omitted occurrences. Describe upper bounds as arithmetic | Clarification and strengthening. Full counts and limits apply even on dense adversarial input. |
| 8 | 6.3, 6.6, Appendix C | Validate evaluator registrations and output, strip unexpected exception payloads at the engine boundary and freeze reachable finding codes | Strengthening. Invalid results and evaluator defects abort the audit. |
| 9 | 11.4, 12 (L9, L14) | Make POSIX descriptor-relative access, cross-platform verification and Windows residual-risk disclosure mandatory release gates | Release requirement. Phase 5 owns the hardening and verification. |
| 10 | 5.6, 12 (L8, L16) | Document raw-byte matching and line counting on unsupported text encodings, and the distinct policy for repository names | Clarification. The general encoding limitation now matches actual evidence scope. |
| 11 | Plan Sections 4, 8, 9 | Run all five approved acceptance fixtures through the internal API and exercise it under runtime safety guards in Phase 3 | Clarification. CLI rendering, output serialization and release-wide checks remain in their scheduled phases. |

### D.4 Phase 4 CLI Integration and Reporting

The public scan uses the accepted Phase 3 evidence, rules, resource limits and scoring.
Phase 4 adds report delivery and its verification. RG-1, RG-2 and RG-3 remain mandatory.

| # | Sections | Change | Class and justification |
|---|---|---|---|
| 1 | 4, 8.1, 8.6 | Connect one validated CLI invocation to one audit and one renderer. Reserve `not_implemented` for compatibility | Planned integration. T-CLI-014 verifies the public scan path and report delivery, replacing the earlier development-stub assertions. |
| 2 | 6.4, 6.5, 8.2, 8.4 | Report valid incomplete outcomes and apply thresholds to the lower score. Failed delivery takes precedence. Keep six-place threshold precision in diagnostics | Clarification. Invariant I4 remains a defect assertion. Scores are never adjusted to hide missing evidence. |
| 3 | 4.3, 9.1-9.3 | Convert the audit outcome through an explicit report field allowlist and deliver the draft 2020-12 schema | Planned addition. Structural checks use a standard-library test validator, and fixture tests verify meaning and order independently. |
| 4 | 8.3, 8.4, 9.3 | Send UTF-8 bytes directly to stdout where possible. Sanitize syntax and threshold diagnostics, and separate them from report data | Implementation detail and strengthening. Explicit bytes avoid locale encoding and newline translation. A broken pipe or failed report encoding returns exit 2. |
| 5 | 8.3, 11.1, 12 (L17) | Validate resolved output identities before scanning and again while writing. Exclusively stage the report and atomically replace the external name | Strengthening. Existing regular destinations are replaced without truncation. Directory-relative POSIX output is separate from the Phase 5 scanner/reader gate. The checked-path fallback retains the documented concurrent-mutation limit. |
| 6 | 9.4-9.6, 12 (L16) | Escape Markdown table delimiters, URL schemes and mentions. List L16 in every format and add a note for incomplete scans | Privacy and display clarification. Escaped filenames remain visible and separate from secret-content redaction. |
| 7 | Plan Sections 5, 8 and 9 | Verify the five approved fixtures in all three formats, plus CLI safety and threshold behavior | Planned verification. Golden bytes are paired with independent assertions for statuses, points, totals, completeness and findings. |

### D.5 Phase 5A Independent Audit and Filesystem Hardening

Phase 5A audited the accepted Phase 4 implementation and implemented RG-1. It changes no
rule ID, weight, archetype, pass condition, limit, secret pattern or finding code, and no
acceptance-fixture expectation. RG-1 and RG-2 remain unverified until the Linux and macOS
runs of Phase 5B; RG-3 is retained.

| # | Sections | Change | Class and justification |
|---|---|---|---|
| 1 | 5.2, 5.4, 5.11, 11.4, 12 (L9, L14) | POSIX traversal and reads use descriptor-relative primitives from a verified root descriptor, with `O_NOFOLLOW` and `O_DIRECTORY` on every component and `fstat` identity checks; at most four descriptors are open at once. Windows keeps the path-based mode | Release gate RG-1 (implementation). Replaces the Phase 2 deviation D.2 change 9. Verified on Windows only with emulated primitives (T-RG-002); real POSIX tests T-RG-001 await Linux and macOS. |
| 2 | 5.11, 8.4 | New error code `unsupported_platform` for a POSIX platform without the required primitives | Strengthening. Fails closed instead of silently using weaker access. Additive; no existing code is renamed or reused. Maintainer review requested. |
| 3 | 9.4 | `$` added to the Markdown escape set | Defect correction D-5A-02. GitHub renders `$...$` as math, so a repository-controlled name could inject formatted text into a rendered report. |
| 4 | 8.3 | State that the published report is a new `0600` file and that the previous destination's permissions are not carried over | Documentation of existing behavior. |
| 5 | 6.4 (I4) | Reviewed reachability: SEC-002 is `inconclusive` for every gap, so a score of 100 never coexists with an incomplete scan and the I4 assertion cannot reject a valid outcome. T-SCO-004 checks an unrelated gap in a conforming tree (score 92, upper bound 100, report delivered) | Verification only; no behavior change. |

### D.6 Phase 5B.1 Cross-Platform CI Preparation

Phase 5B.1 prepares, but does not run, the cross-platform verification. It changes no rule
ID, weight, archetype, pass condition, limit, secret pattern, finding code or report
format. RG-1 and RG-2 remain unverified; RG-3 is retained.

| # | Sections | Change | Class and justification |
|---|---|---|---|
| 1 | 2 (TC-3), 9.2 | `jsonschema` added to the `dev` group only; standard Draft 2020-12 validation of the schema and of golden and CLI reports (T-RPT-011) | Approved verification tooling. Runtime dependencies stay empty; the standard-library validator is retained because it refuses unknown keywords. |
| 2 | 11.3 (P5, P6), 11.4 | CI workflow over three systems and three Python versions, with mandatory real POSIX tests and evidence artifacts (T-XPL-001, T-XPL-004) | Release-gate preparation. Nothing is verified until a real run succeeds. |
| 3 | 5.11 | The descriptor-relative primitives are inspected once, at import of the scanner | Clarification of "chosen once per process". A test wrapper around `os.open` or `os.scandir` no longer changes the access mode; previously it would have made a POSIX run refuse with `unsupported_platform`. |
| 4 | 11.4 | T-RG-001 gains a test that observes descriptor-relative access in use, and asserts built-in primitives | Strengthening of the RG-1 evidence; the eight Phase 5A tests are unchanged in substance. |
| 5 | 11.4 | Phase 5B.2 preflight: the evidence gate rejects stale, inconsistent or duplicated JUnit results and always records its summary (T-XPL-005) | Strengthening found in the pre-push review; the gate previously relied only on the runner being ephemeral. |

### D.7 Phase 5C Packaging and Release Readiness

Phase 5C prepares a release candidate after the accepted Phase 5B.2 verification. It
changes no rule ID, weight, archetype, pass condition, recognized name, limit, secret
pattern, finding code, CLI contract, report format or acceptance-fixture expectation, and
no runtime code. RG-1 and RG-2 are verified for commit `f422ae8` (Section 11.4); the
candidate commit is verified only by its own CI run. RG-3 is retained.

| # | Sections | Change | Class and justification |
|---|---|---|---|
| 1 | 2 (TC-4), 11.5 | Release distributions are built once on Linux with a hash-pinned backend and verified by T-PKG-001 and T-PKG-002 on all nine configurations; reproducibility is documented | Planned Phase 5 packaging verification. No publishing step. |
| 2 | 11.4 | Record the Phase 5B.2 verification and its scope | Documentation of accepted evidence. |
| 3 | 5.11, 12 (L14) | Replace the "not yet verified" statements with the verified scope | Documentation of accepted evidence. |
| 4 | 12 (L18) | Document the CI-005 presence heuristic | Disclosure of a known heuristic limitation; the rule is unchanged. |
| 5 | 11.4 | Synthetic secret-shaped values no longer appear in test IDs (T-SEC-007); the descriptor-count precondition of a T-RG-001 test is a capability probe | Test-quality corrections deferred from Phase 5B.2. Detection patterns and coverage are unchanged. |
| 6 | 2 (TC-6) | Package classifiers name the three verified operating systems and CPython instead of "OS Independent"; the development status classifier is `3 - Alpha` | Accuracy of metadata claims; the stage is a maintainer decision (Phase 6A). |
