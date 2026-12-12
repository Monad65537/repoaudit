# Changelog

All notable changes to this project are documented in this file. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project intends to follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- Documentation records the published 0.1.0 release: README installation from the release
  wheel, the release verification run, and the active private vulnerability reporting
  channel in SECURITY.md. The README warns that the name `repoaudit` on PyPI belongs to an
  unrelated project. No code, dependency or test change.

## [0.1.0] - 2026-12-12

First public release, published as a GitHub pre-release (alpha) from commit `36ebfaf`,
tag `v0.1.0`, with the wheel and sdist built and verified by workflow run 49022470347.
Not published on PyPI.

### Added

- Product specification, implementation plan and requirements traceability matrix.
- Project packaging with a `src/` layout, an empty runtime dependency list and a `uv.lock`
  lockfile for the development tools (pytest, Ruff and, for standard JSON Schema
  validation in tests, jsonschema).
- Foundation modules: immutable domain models, rule metadata models, rule statuses and
  result bases, category definitions, resource limits, stable error and exit codes, path
  validation and normalization primitives, and threshold parsing.
- Metadata catalog of the 34 audit rules with structural validation.
- Command-line help, version and scan argument validation.
- Internal directory scanner: breadth-first, deterministic traversal based on `lstat`;
  links, junctions and name-surrogate reparse points are recorded and never followed;
  offline files and other reparse points are recorded as coverage gaps; documented
  directory exclusions; depth, entry and per-directory entry limits that bound the work
  performed; detection of directories replaced during the scan and of name collisions.
- Internal file reader: read-once, read-only, bounded chunked reads under a total read
  budget; revalidation of ancestor directories and the file before opening; descriptor
  identity checks and change detection after reading; binary detection, UTF-8/UTF-16
  decoding and line counting; file content that is not exposed by representations or
  serialization.
- Immutable scan and read result models that distinguish exclusions from coverage gaps.
- Internal audit pipeline with priority reads, potential-secret detection, static manifest
  and CI facts, all 34 rule evaluators, prerequisite handling and conservative score bounds.
- Five independently scored acceptance repositories and a frozen finding-code catalog.
- Public scan execution with text, JSON and Markdown reports, threshold exit codes and
  optional atomic output outside the scanned repository. The public CLI replaces the
  earlier `not_implemented` development stub.
- Versioned JSON Schema and 15 golden reports checked against independent fixture results.
- POSIX descriptor-relative traversal and reads (release gate RG-1, verified on Linux and
  macOS): directories are opened component by component from a verified root
  descriptor with `O_DIRECTORY` and `O_NOFOLLOW`, checked by identity, listed through
  their descriptors, and files are opened relative to their verified parent. At most four
  descriptors are open at once. Windows keeps the documented path-based mode. A POSIX
  platform without the required primitives is refused with `unsupported_platform`.
- Standard Draft 2020-12 validation of the JSON report schema, the golden JSON reports and
  CLI reports with the development-only `jsonschema` package.
- CI workflow for Linux, Windows and macOS with Python 3.12, 3.13 and 3.14: read-only
  permissions, actions pinned to full commit SHAs, locked installs, and a mandatory step
  that fails unless every real POSIX descriptor-access test passes on Linux and macOS,
  using only a JUnit report that is fresh and internally consistent. Commit `f422ae8`
  passed all nine configurations (workflow run 48995572010), verifying release gates RG-1
  and RG-2.
- Release distributions: the CI workflow builds the sdist and the wheel once on Linux with
  a hash-pinned build backend, and every matrix job installs and tests those files.
  Packaging tests check archive contents, metadata, the console entry point and the
  installed command outside the source tree.
- Remaining release tests: subprocess determinism across hash seeds, locales and console
  encodings; creation order and timestamps; tight resource limits; POSIX-only file names;
  CRLF and LF variants; and a self-audit without secret findings.
- `.github/dependabot.yml` for GitHub Actions and the uv lockfile.
- `docs/RULES.md`, generated from the rule catalog and checked by a test.
- `docs/RELEASE_AUDIT.md`, the release audit for 0.1.0.

### Changed

- Package classifiers name the verified operating systems (Windows, Linux, macOS) and
  CPython instead of "OS Independent", and the development status is Alpha (previously
  Pre-Alpha); project URLs added. No runtime change.
- README rewritten as public documentation; SECURITY.md states that no private reporting
  channel is active yet and documents the known limitations.
- Tests use descriptive IDs for synthetic secret cases, so no secret-shaped value appears
  in test IDs or CI reports, and the descriptor-count precondition of a POSIX test is a
  capability probe.

### Fixed

- A POSIX regression test reused a file reader that had already read every file; it now
  uses a fresh reader (test-only change, commit `f422ae8`).

- Markdown reports escape `$`, so repository-controlled names cannot render as GitHub math.
- The descriptor-relative access capability is evaluated once per process, so the access
  mode cannot change during a run.
- Root CI configurations participate in priority reads and content retention. Recognized
  locations preserve readable case variants alongside unavailable ones.
- Manifest facts preserve actual TOML key boundaries. Malformed configuration contributes
  diagnostics without granting content-based credit.
- Display paths escape non-printable Unicode characters. The internal audit result carries
  report-facing metadata only. Filenames remain visible as described by limitation L16.
- Report stdout uses UTF-8/LF, including redirects under Windows console encodings.
  Output failures fail the command before threshold results are announced.

[Unreleased]: https://github.com/Monad65537/repoaudit/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Monad65537/repoaudit/releases/tag/v0.1.0
