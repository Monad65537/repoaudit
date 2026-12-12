# Changelog

All notable changes to this project are documented in this file. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project intends to follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

No version has been released yet. The current development work targets version 0.1.0.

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
- POSIX descriptor-relative traversal and reads (release gate RG-1, not yet verified on
  Linux or macOS): directories are opened component by component from a verified root
  descriptor with `O_DIRECTORY` and `O_NOFOLLOW`, checked by identity, listed through
  their descriptors, and files are opened relative to their verified parent. At most four
  descriptors are open at once. Windows keeps the documented path-based mode. A POSIX
  platform without the required primitives is refused with `unsupported_platform`.
- Standard Draft 2020-12 validation of the JSON report schema, the golden JSON reports and
  CLI reports with the development-only `jsonschema` package.
- CI workflow for Linux, Windows and macOS with Python 3.12, 3.13 and 3.14: read-only
  permissions, actions pinned to full commit SHAs, locked installs, and a mandatory step
  that fails unless every real POSIX descriptor-access test passes on Linux and macOS,
  using only a JUnit report that is fresh and internally consistent.
  The workflow has not run yet.

### Fixed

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
