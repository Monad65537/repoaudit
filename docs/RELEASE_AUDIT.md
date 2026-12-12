# RepoAudit 0.1.0 Release Audit

| Field | Value |
|---|---|
| Product | RepoAudit 0.1.0 |
| Specification | `SPECIFICATION.md`, version 0.1.0, report schema 1.0, change record through Appendix D.7 |
| Verified baseline commit | `f422ae831c33dccab880c39453a4d9ef513e5efd` (CI run 48995572010) |
| Released commit | `36ebfaf53d63661cc764e18246e98132986dd16c`, annotated tag `v0.1.0` |
| Release CI | Workflow run [49022470347](https://github.com/Monad65537/repoaudit/actions/runs/49022470347) (push, attempt 1): all ten jobs succeeded |
| Publication status | Published on 2026-12-12 as the GitHub pre-release [v0.1.0](https://github.com/Monad65537/repoaudit/releases/tag/v0.1.0) with the CI-built wheel and sdist and `SHA256SUMS.txt`. Not published on PyPI. |

This document summarizes the evidence for releasing 0.1.0. It distinguishes the
historical baseline commit verified in Phase 5B.2 from the released commit, which was
verified by its own CI run (Section 4) before publication.

## 1. Product Scope

RepoAudit is a deterministic, offline Python command-line tool that statically audits the
hygiene of a local directory against 34 documented rules in six categories (20, 15, 20,
15, 20 and 10 points; 100 in total) and reports the result as text, JSON (schema 1.0) or
Markdown. It reports a lower score, an upper bound that adds inconclusive rules, and
whether the scan was complete. It exits with 0, 1 (below `--fail-under`) or 2 (invalid
input or operational failure).

Out of scope: executing or building the repository, Git history, network lookups,
vulnerability scanning, sandboxing and automatic fixes.

## 2. Accepted Correctness Invariants

The following hold for the release and are enforced by tests (SPECIFICATION.md and
AGENTS.md):

- Runtime uses the Python standard library only; the package declares no dependencies.
- No code from the scanned repository is executed; `src/` contains no process creation,
  `eval`/`exec`, dynamic import of scanned paths, serialization modules or `ctypes`, and
  no network module (T-SAF-004, forbidden-import checks).
- The scanned repository is never modified, and reports cannot be written inside it.
- Links, junctions and other name-surrogate reparse points are recorded and never
  followed; offline and cloud-placeholder files are never opened.
- All traversal and reads are bounded by documented limits.
- Reports are deterministic: no timestamps, absolute paths, host or user names, and byte-
  identical output for identical inputs regardless of hash seed, locale, console encoding,
  creation order and timestamps (T-DET-001 to T-DET-004).
- Evidence honesty: missing evidence yields `inconclusive`, never `pass`; there is no
  credit for empty subject sets; the threshold applies to the lower score.
- Secret matches record only the pattern ID and line number; values are never stored,
  logged or printed.
- Every coverage-affecting error is recorded as a skip or diagnostic; unexpected
  exceptions exit with code 2.
- Repository-derived strings are escaped for each output format.

Frozen for 0.1.0: the 34 rule IDs and weights, the six category maxima, the 100-point
total, the 13 secret patterns, the finding codes, the resource limits, the CLI contract
and the five acceptance-fixture scores (0, 22, 100, 45, and 90 with upper bound 100).

## 3. Verification Methodology

- **Unit, rule and acceptance tests.** Every rule has pass, fail and, where reachable,
  inconclusive tests. Five acceptance repositories have manually calculated scores with a
  per-rule justification. Fifteen golden reports are compared byte for byte.
- **Independent schema validation.** JSON reports are validated with a standard-library
  validator and with the development-only `jsonschema` Draft 2020-12 validator.
- **Real and simulated tests.** File-system capabilities (links, junctions, named pipes,
  permission denial, unusual names, descriptor-relative access) are detected by probes
  that perform the real operation; a test skips only when the probe fails. Races and
  unavailable primitives are simulated by narrowly scoped helpers. Each test states
  whether it is real or simulated.
- **Cross-platform CI.** `.github/workflows/ci.yml` runs the full suite on three operating
  systems and three Python versions. On Linux and macOS a separate gate requires every one
  of the nine real POSIX descriptor-access tests (T-RG-001) to run exactly once and pass,
  using only a fresh, internally consistent JUnit report (T-XPL-005).
- **Packaging.** The distributions are built once and tested on every configuration
  (Section 7).
- **Self-audit.** RepoAudit audits its own repository without secret findings
  (T-ACC-006).

## 4. Cross-Platform Verification Evidence

Baseline commit `f422ae831c33dccab880c39453a4d9ef513e5efd`, workflow run 48995572010
(push event, attempt 1), all nine jobs successful:

| Runner image (version) | OS | Architecture | CPython | Passed | Skipped | Failed |
|---|---|---|---|---|---|---|
| ubuntu-26.04 (20261129.15.1) | Ubuntu 26.04.1 | x86_64 | 3.12.15, 3.13.16, 3.14.8 | 1,659 per job | 13 | 0 |
| macos-26-arm64 (20261207.0551.1) | macOS 26.7.3 | arm64 | 3.12.15, 3.13.16, 3.14.8 | 1,657 per job | 15 | 0 |
| windows-2025-vs2026 (20261207.335.1) | Windows Server 2025 (10.0.26100) | x64 | 3.12.15, 3.13.16, 3.14.8 | 1,652 per job | 20 | 0 |

- Mandatory POSIX verification: 9 tests on 6 configurations, 54 executions, 54 passed,
  0 skipped. Descriptor-relative mode was recorded as active on every Linux and macOS job.
- Acceptance fixtures (five scores), 15 golden reports, schema validation and the CLI
  smoke tests (all three formats) passed on every job. The self-audit scored 94 of 94.
- Capability skips. Linux: 10 junction, 2 offline-attribute, 1 case-sensitivity. macOS:
  10 junction, 2 offline-attribute, 1 case-insensitivity, 1 Unicode normalization, 1
  invalid-UTF-8 name. Windows: 9 descriptor-relative primitives, 2 named pipes, 3
  permission denial (administrator or ACL semantics), 5 names that NTFS rejects or does
  not preserve, 1 case-insensitivity.
- An earlier run (48994370087, commit `f0e3638`) failed on the six POSIX jobs because of
  a defect in one test, which reused a reader that had already read every file. The test-only
  correction (3 added lines) is the change between the two commits.

Released commit `36ebfaf53d63661cc764e18246e98132986dd16c`, workflow run
[49022470347](https://github.com/Monad65537/repoaudit/actions/runs/49022470347) (push, attempt 1), all ten jobs successful: one Linux job that built
the distributions once (and checked their contents and metadata) and the nine
verification jobs on the same runner images and CPython versions as above. Each
configuration collected 1,704 tests, with no failures:

| Runner image | Passed | Skipped |
|---|---|---|
| ubuntu-26.04 | 1,686 per job | 18 |
| macos-26 | 1,684 per job | 20 |
| windows-2025 | 1,678 per job | 26 |

- Compared with the baseline, each job skips the 5 installed-distribution tests in the
  full-suite step, because they run in their own required step; Windows also skips the
  POSIX-only name test (T-XPL-002), which NTFS cannot represent. Every other skip is the
  same capability skip as above.
- Mandatory POSIX verification: 54 executions, 54 passed, 0 skipped; descriptor-relative
  mode active on every Linux and macOS job.
- Installed-distribution tests (T-PKG-001, T-PKG-002): 45 executions, 45 passed, against
  the files of the build job, downloaded with digest verification.
- Acceptance fixtures, 15 golden reports, schema validation and the CLI smoke tests passed
  on every job. The self-audit scored 96 of 96.

Release gates (SPECIFICATION.md 11.4): RG-1 and RG-2 are verified for the baseline commit
and for the released commit, each with that matrix. RG-3 (documented Windows residual
races) is retained. Commits after the release are verified only by their own runs.

Not verified: other operating systems and versions, other architectures (for example
Linux arm64, macOS x86_64 or Windows arm64), Python implementations other than CPython,
Python versions other than 3.12 to 3.14, and file systems other than those of the runner
images.

## 5. Filesystem Safety Guarantees and Limitations

Guarantees, as tested:

- On Linux and macOS, traversal and reads are descriptor-relative from a verified root
  descriptor, with `O_NOFOLLOW` (and `O_DIRECTORY` for directories) on every component and
  identity checks; at most four descriptors are open at once. A replaced ancestor, a
  substituted link or FIFO, and a permission change after listing are refused or recorded.
- On Windows, traversal and reads are path-based with `lstat` identity revalidation.
- A POSIX platform without the required primitives is refused (exit 2) rather than scanned
  with weaker access.

Limitations (SPECIFICATION.md Section 12):

- On Windows, a file or ancestor directory swapped for a link exactly at open time cannot
  be fully excluded; identity, size and time checks reduce but do not eliminate this race
  (L9, L14). External report output has a comparable residual race (L17).
- Traversal is not atomic; changes that are reverted between checks, or that preserve
  identity, size and modification time, are not detected (L14).
- Auditing a tree that an adversary modifies concurrently is outside the supported use.

The verification is finite: it covers the listed systems, interpreters and test cases.
RepoAudit does not claim race-free operation or sandbox-grade isolation.

## 6. Privacy Limitations

- Matched secret values are never stored or printed; findings contain the pattern ID,
  path and line only.
- File and directory names appear in reports in escaped form and are not redacted; a
  secret embedded in a name is disclosed (L16).
- Finding locations and counts (for example the number of README characters) are
  disclosed by design.
- Reports contain no absolute paths, host or user names and no timestamps.

## 7. Packaging Verification

- **Metadata.** Distribution and import name `repoaudit`; version 0.1.0 (defined once in
  `repoaudit/__init__.py`); `Requires-Python >=3.12`; PEP 639 license expression `MIT`
  with `LICENSE` (Copyright (c) 2026 Monad); console entry point
  `repoaudit = repoaudit.cli:main`; `py.typed`; no `Requires-Dist`. The development tools
  (pytest, Ruff, jsonschema) are a PEP 735 dependency group and never runtime
  requirements. The classifiers declare development status `3 - Alpha` and name only the
  verified operating systems and CPython 3.12, 3.13 and 3.14.
- **Build.** `uv build --build-constraints .github/build-constraints.txt --require-hashes`
  builds the sdist in an isolated environment with setuptools 84.2.1, pinned by version
  and hash, and builds the wheel from the sdist. In CI a single Linux job builds both with
  `SOURCE_DATE_EPOCH` set to the commit time and uploads them.
- **Checks on every configuration (T-PKG-001, T-PKG-002).** The checks cover:
  - exact archive contents, core metadata, `RECORD` hashes and the entry point;
  - no secret-pattern match and no build-machine path in any member;
  - installation of the wheel into a fresh virtual environment without development tools;
  - running the installed console script and module from outside the source tree.

  The run itself covers version, help, all three formats, exit codes 0, 1 and 2, and
  `--output`. The build job also installs the sdist into a fresh environment.
- **Local verification before release (Windows, CPython 3.12.10, 3.13.16 and
  3.14.7).** On each version:
  - The packaging tests passed (5 of 5).
  - The sdist installed and ran correctly in an environment that contained only
    `repoaudit`.
  - `twine check --strict` and `check-wheel-contents` passed, run in isolated tool
    environments that are not project dependencies.
  - `packaging.metadata` validation passed.

  Local Windows builds differ in metadata line endings and are not release artifacts.
- **Release artifacts.** The files built by the Linux build job of run 49022470347 and
  attached unchanged to the v0.1.0 release:

  | File | Bytes | SHA-256 |
  |---|---|---|
  | `repoaudit-0.1.0-py3-none-any.whl` | 96,925 | `eed933149ce2e79fb89b167e17e92ba3015db13a275b7212bb051e969e864398` |
  | `repoaudit-0.1.0.tar.gz` | 83,441 | `269cd66b3f3b923e3b7e6f6a41f78fb1b53c97c0b881f80c968e7fb1bd1ac676` |

  Every verification job recorded these hashes for the files it tested. The files were
  downloaded again from the public release and matched; the wheel installed from its
  public URL into fresh environments with CPython 3.12, 3.13 and 3.14 and passed the
  version, help, format, threshold and output checks.
- **Reproducibility.**
  - The source inputs are reproducible: the committed tree and the hash-pinned backend.
  - The wheel is byte-for-byte reproducible with the same `SOURCE_DATE_EPOCH` on the same
    platform: two such builds produced identical files.
  - The sdist is reproducible in its member names, order, modes and contents only. Not
    byte-for-byte: setuptools 84.2.1 writes the build time into the gzip header and into
    14 generated members, and other members carry the checkout's modification times.
  - setuptools writes metadata files with CRLF line endings on Windows. Builds on
    different operating systems therefore differ in those files.

## 8. Dependency Policy

- Runtime: none. `[project].dependencies` is empty; adding one requires maintainer
  approval.
- Development: pytest, Ruff and jsonschema, locked in `uv.lock`, installed with
  `uv sync --locked`.
- Build: setuptools, pinned by version and hash in `.github/build-constraints.txt` for
  release builds.
- CI: every action pinned to a full commit SHA with its release; uv pinned to 0.13.1 with
  checksum verification; read-only token permissions; no credentials; no publishing
  step.
- Updates: `.github/dependabot.yml` proposes monthly, grouped updates for GitHub Actions
  and the uv lockfile as pull requests for review. The uv version in the workflow and the
  build backend pin are updated deliberately.

## 9. Known Heuristic Limitations

- Keyword and line-pattern rules can be satisfied by superficial content and can miss
  unconventional setups (L1, L4, L6).
- The secret detector covers 13 patterns in the working tree, not Git history (L2, L3).
- CI-005 credits any build or release pattern, including `actions/upload-artifact` used
  only for test results (L18). RepoAudit's own workflow also builds distributions, so its
  CI-005 pass does not depend on this heuristic.
- Self-audit of the released commit: 96 of 96, complete; SEC-002 passes. The score is 2 points
  higher than the baseline's 94 because `.github/dependabot.yml` satisfies SEC-005. The
  rules that still fail are TST-005 (coverage measurement), MNT-003 (pre-commit hooks) and
  MNT-006 (static type checker). They reflect tooling the project does not use, and the
  project was not changed only to raise its own score.

## 10. Publication Record (Phase 6)

1. Phase 6A: the classifier was set to `3 - Alpha` and the released commit passed workflow
   run 49022470347 (Section 4).
2. The repository was made public on 2026-12-12 and GitHub private vulnerability reporting
   was enabled: [https://github.com/Monad65537/repoaudit/security/advisories/new](https://github.com/Monad65537/repoaudit/security/advisories/new).
3. The annotated tag `v0.1.0` points to the released commit. The GitHub pre-release
   [v0.1.0](https://github.com/Monad65537/repoaudit/releases/tag/v0.1.0) attaches the two CI-built distributions and `SHA256SUMS.txt`
   (Section 7).
4. The documentation was reconciled afterwards in a separate documentation-only commit on
   `main`. That commit is not the released source commit and is verified only by its own
   CI run.
5. No package-index upload was made. The name `repoaudit` on PyPI belongs to an unrelated
   project, so a future index upload needs a different distribution name, which requires
   a new release.
