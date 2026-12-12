# RepoAudit Rule Catalog

<!-- Generated from src/repoaudit/rules/catalog.py by tests/helpers/rules_doc.py;
     do not edit by hand. SPECIFICATION.md Section 7 is normative. -->

RepoAudit 0.1.0 evaluates 34 rules worth 100 points in six categories. A rule earns its weight only when it passes; an inconclusive rule adds its weight to the upper bound only. Rule IDs are permanent. See SPECIFICATION.md Section 6 for the statuses and Section 7 for the exact pass conditions, recognized names and patterns.

| Category | Rules | Maximum points |
|---|---|---|
| Documentation | DOC-001..DOC-007 | 20 |
| Repository structure | STR-001..STR-006 | 15 |
| Testing | TST-001..TST-005 | 20 |
| CI/CD | CI-001..CI-005 | 15 |
| Security hygiene | SEC-001..SEC-005 | 20 |
| Maintainability | MNT-001..MNT-006 | 10 |
| **Total** | | **100** |

## Documentation (20 points)

### DOC-001 - README file present at root

Weight 4; presence; deterministic; failure severity medium.

- Checks: Checks that the repository root contains a README file.
- Evidence: A regular file at the root named README or README.\<ext\>, with ext one of md, markdown, rst, txt, adoc, asciidoc or org (case-insensitive).
- Recommendation: Add a README file at the repository root that explains what the project does, how to install it and how to use it.

### DOC-002 - README has substantive content

Weight 2; presence; heuristic; failure severity low; prerequisite DOC-001.

- Checks: Checks that the primary README contains substantive text.
- Evidence: The primary README decodes as UTF-8 or BOM-marked UTF-16 text and contains at least 300 non-whitespace characters.
- Recommendation: Expand the README with a project description, installation steps, usage examples and links to further documentation.

### DOC-003 - README documents installation

Weight 3; presence; heuristic; failure severity low; prerequisite DOC-001.

- Checks: Checks that the primary README has an installation section.
- Evidence: A heading of the primary README outside fenced code blocks matches install, installation, installing, setup, set up or getting started (case-insensitive).
- Recommendation: Add an 'Installation' section to the README describing supported platforms, prerequisites and installation commands.

### DOC-004 - README documents usage

Weight 3; presence; heuristic; failure severity low; prerequisite DOC-001.

- Checks: Checks that the primary README has a usage section.
- Evidence: A heading of the primary README outside fenced code blocks matches usage, example, examples, quick start, quickstart, tutorial or how to use (case-insensitive).
- Recommendation: Add a 'Usage' section to the README with at least one runnable example.

### DOC-005 - License file present with content

Weight 4; presence; deterministic; failure severity medium.

- Checks: Checks that the repository root contains a license file with license text.
- Evidence: A regular root file named LICENSE, LICENCE, COPYING or UNLICENSE (optionally with extension md, txt or rst), or LICENSE-\* or LICENCE-\*, that decodes as text with at least 100 non-whitespace characters.
- Recommendation: Add a LICENSE file containing the full text of the project's license.

### DOC-006 - Changelog present

Weight 2; presence; deterministic; failure severity low.

- Checks: Checks that a changelog is present.
- Evidence: A non-empty regular file in the root or docs/ whose stem is changelog, changes, history, news, releases, release-notes or release\_notes, with a documentation extension or none.
- Recommendation: Add a CHANGELOG file that records notable changes for each release.

### DOC-007 - Contribution guide present

Weight 2; presence; deterministic; failure severity low.

- Checks: Checks that a contribution guide is present.
- Evidence: A non-empty regular file named CONTRIBUTING, with a documentation extension or none, in the root, docs/ or .github/.
- Recommendation: Add a CONTRIBUTING file describing how to set up a development environment, run tests and submit changes.

## Repository structure (15 points)

### STR-001 - Git ignore file defines patterns

Weight 3; presence; deterministic; failure severity medium.

- Checks: Checks that the repository root has a .gitignore file with a pattern.
- Evidence: The root .gitignore decodes as text and contains a line that is neither blank nor a comment.
- Recommendation: Add a .gitignore file that excludes build outputs, caches, virtual environments and local configuration.

### STR-002 - Project manifest present at root

Weight 4; presence; deterministic; failure severity medium.

- Checks: Checks that the repository root contains a recognized project manifest.
- Evidence: A regular root file matching the manifest list of SPECIFICATION.md Appendix A.4, such as pyproject.toml, package.json, Cargo.toml or go.mod.
- Recommendation: Add a standard project manifest (for example pyproject.toml, package.json, Cargo.toml or go.mod) that declares metadata and dependencies.

### STR-003 - Git attributes file defines rules

Weight 2; presence; deterministic; failure severity low.

- Checks: Checks that the repository root has a .gitattributes file with a rule.
- Evidence: The root .gitattributes decodes as text and contains a line that is neither blank nor a comment.
- Recommendation: Add a .gitattributes file that normalizes line endings (for example '\* text=auto eol=lf') and marks binary files.

### STR-004 - No files larger than 10 MiB

Weight 2; absence; deterministic; failure severity low.

- Checks: Checks that no file is larger than 10 MiB.
- Evidence: Sizes of all non-excluded regular files from lstat in a complete traversal; every file is at most 10,485,760 bytes.
- Recommendation: Remove large files from the repository or store them with a dedicated large-file mechanism such as Git LFS or release assets.

### STR-005 - File names are portable across platforms

Weight 2; absence; deterministic; failure severity low.

- Checks: Checks that every file and directory name is valid and distinct on Windows, macOS and Linux.
- Evidence: In a complete traversal, no non-excluded entry name contains a reserved or control character, uses a reserved device name, ends with a space or period, or collides case-insensitively with a sibling.
- Recommendation: Rename files so they are valid and distinct on Windows, macOS and Linux.

### STR-006 - Root directory is not cluttered

Weight 2; measurement; deterministic; failure severity low.

- Checks: Checks that the repository root does not contain an excessive number of files.
- Evidence: The fully listed root contains between 1 and 30 regular files whose names do not start with a period.
- Recommendation: Move auxiliary files from the repository root into dedicated directories such as docs/, scripts/ or config/.

## Testing (20 points)

### TST-001 - Test files present

Weight 6; presence; heuristic; failure severity medium.

- Checks: Checks that the repository contains automated test files.
- Evidence: At least one source file located in a test directory or named according to a recognized test naming convention (SPECIFICATION.md Appendix A.6).
- Recommendation: Add automated tests in a dedicated tests/ directory using the standard test framework for the project's language.

### TST-002 - Test-to-source file ratio of at least 10 percent

Weight 4; measurement; heuristic; failure severity low.

- Checks: Checks that the number of test files is at least 10 percent of the number of non-test source files.
- Evidence: With T test files and S non-test source files counted in a complete traversal: T \>= 1 and 10 \* T \>= S.
- Recommendation: Increase test coverage of the code base by adding test modules for untested source modules.

### TST-003 - Test runner configuration present

Weight 4; presence; heuristic; failure severity low.

- Checks: Checks that a test runner is configured.
- Evidence: A test configuration file (Appendix A.7), a pytest section in pyproject.toml or setup.cfg, tox.ini, a non-default package.json test script, or a manifest of a language with a built-in test runner.
- Recommendation: Configure the test runner explicitly (for example \[tool.pytest.ini\_options\] in pyproject.toml) so tests run consistently for every contributor.

### TST-004 - CI runs automated tests

Weight 4; presence; heuristic; failure severity medium; prerequisite CI-001.

- Checks: Checks that CI configuration runs automated tests.
- Evidence: A non-comment line of a CI file matches a recognized test command (Appendix B.1).
- Recommendation: Add a CI step that runs the full automated test suite on every push and pull request.

### TST-005 - Test coverage measurement configured

Weight 2; presence; heuristic; failure severity low.

- Checks: Checks that test coverage measurement is configured.
- Evidence: A coverage configuration file (Appendix A.8), coverage settings in pyproject.toml, setup.cfg, tox.ini or package.json, or a coverage marker (Appendix B.2) in a CI or tool configuration file.
- Recommendation: Measure test coverage (for example with coverage.py or the coverage option of your test runner) and report it in CI.

## CI/CD (15 points)

### CI-001 - CI configuration present

Weight 5; presence; deterministic; failure severity medium.

- Checks: Checks that continuous integration configuration is present.
- Evidence: A non-empty regular CI file at a recognized location (Appendix A.9).
- Recommendation: Add a continuous integration workflow that runs on every push and pull request.

### CI-002 - CI runs static analysis

Weight 3; presence; heuristic; failure severity low; prerequisite CI-001.

- Checks: Checks that CI runs static analysis.
- Evidence: A non-comment line of a CI file matches a recognized linter, formatter check or type checker command (Appendix B.3).
- Recommendation: Run a linter, formatter check or type checker in CI.

### CI-003 - CI action references pinned to commit SHAs

Weight 3; absence; heuristic; failure severity medium; prerequisite CI-001.

- Checks: Checks that CI action references are pinned to full commit SHAs.
- Evidence: All CI files were read and every uses: reference is local, a Docker image pinned by sha256 digest, or owner/repo\[/path\]@\<40 lowercase hexadecimal characters\>.
- Recommendation: Pin every third-party action to a full 40-character commit SHA and record the version in a trailing comment; let dependency-update automation propose updates.

### CI-004 - CI does not pipe remote scripts into a shell

Weight 2; absence; heuristic; failure severity medium; prerequisite CI-001.

- Checks: Checks that CI does not pipe downloaded scripts directly into a shell or interpreter.
- Evidence: All CI files were read and no non-comment line matches a pipe-to-shell pattern (Appendix B.4).
- Recommendation: Download scripts to a file, verify a checksum or signature, then execute them; prefer pinned, versioned installers or actions.

### CI-005 - Build or release automation present

Weight 2; presence; heuristic; failure severity low; prerequisite CI-001.

- Checks: Checks that CI builds or publishes distributable artifacts.
- Evidence: A non-comment line of a CI file matches a build or release command (Appendix B.5), or a release configuration file (Appendix A.10) exists.
- Recommendation: Automate building distributable artifacts (and, where applicable, publishing releases) in CI.

## Security hygiene (20 points)

### SEC-001 - Security policy present

Weight 4; presence; deterministic; failure severity medium.

- Checks: Checks that a security policy is present.
- Evidence: A non-empty regular file named SECURITY, with a documentation extension or none, in the root, docs/ or .github/.
- Recommendation: Add a SECURITY.md describing supported versions and how to report vulnerabilities privately.

### SEC-002 - No potential secrets detected

Weight 8; absence; heuristic; failure severity high.

- Checks: Checks scanned text files for a documented, limited set of potential secret patterns.
- Evidence: Every in-scope text file was fully read and none matches a secret pattern of SPECIFICATION.md Section 10. Matched values are never recorded.
- Recommendation: Remove the potential secret from the repository, rotate the credential, and purge it from version-control history if it was ever committed.

### SEC-003 - No sensitive files present

Weight 4; absence; heuristic; failure severity high.

- Checks: Checks that no files with names typical of private keys, credential stores or environment files are present.
- Evidence: In a complete traversal, no non-excluded file or link name matches the sensitive-name list (Appendix A.11).
- Recommendation: Remove private keys, credential stores and environment files from the repository, rotate any exposed credentials, and add the patterns to .gitignore.

### SEC-004 - Git ignore file excludes environment files

Weight 2; presence; deterministic; failure severity low; prerequisite STR-001.

- Checks: Checks that the root .gitignore excludes environment files.
- Evidence: A trimmed line of the root .gitignore equals one of .env, /.env, .env\*, /.env\*, .env.\*, /.env.\*, \*.env, \*.env\*, \*\*/.env or \*\*/.env\*.
- Recommendation: Add '.env' (and related patterns such as '.env.\*') to .gitignore so local environment files are never committed; keep a committed '.env.example' instead.

### SEC-005 - Dependency update automation configured

Weight 2; presence; deterministic; failure severity low.

- Checks: Checks that automated dependency updates are configured.
- Evidence: A non-empty Dependabot or Renovate configuration file at a recognized location (Appendix A.12).
- Recommendation: Enable automated dependency updates (for example Dependabot or Renovate) so vulnerable dependencies are upgraded promptly.

## Maintainability (10 points)

### MNT-001 - Linter or formatter configured

Weight 3; presence; deterministic; failure severity low.

- Checks: Checks that a linter or formatter is configured.
- Evidence: A linter or formatter configuration file (Appendix A.13), a corresponding tool table in pyproject.toml, a corresponding section in setup.cfg or tox.ini, or an eslintConfig or prettier key in package.json.
- Recommendation: Configure a linter and formatter (for example Ruff, ESLint with Prettier, golangci-lint or rustfmt) and commit the configuration.

### MNT-002 - EditorConfig present

Weight 1; presence; deterministic; failure severity info.

- Checks: Checks that an EditorConfig file is present.
- Evidence: A non-empty regular .editorconfig file at the root.
- Recommendation: Add an .editorconfig file to keep indentation, encoding and line endings consistent across editors.

### MNT-003 - Pre-commit hook framework configured

Weight 1; presence; deterministic; failure severity info.

- Checks: Checks that a pre-commit hook framework is configured.
- Evidence: A pre-commit or Lefthook configuration file at the root, or a root .husky directory containing a regular file. Hooks are never executed.
- Recommendation: Configure pre-commit hooks (for example with pre-commit) that run formatting and lint checks before each commit.

### MNT-004 - Dependency lockfile present

Weight 2; presence; heuristic; failure severity low.

- Checks: Checks that a dependency lockfile or fully pinned requirements file exists.
- Evidence: A non-empty root lockfile (Appendix A.14), or a root requirements\*.txt file whose every requirement line pins a version with == or ===.
- Recommendation: Commit a lockfile (or fully pinned requirements) so builds resolve the same dependency versions.

### MNT-005 - No source file exceeds 1,000 lines

Weight 2; absence; deterministic; failure severity low.

- Checks: Checks that no source file exceeds 1,000 lines.
- Evidence: In a complete traversal, every source file (Appendix A.5) was read and has at most 1,000 lines.
- Recommendation: Split very long source files into smaller, cohesive modules.

### MNT-006 - Static type checking configured

Weight 1; presence; heuristic; failure severity info.

- Checks: Checks that static type checking is configured.
- Evidence: A type checker configuration file (Appendix A.15), a type checker table in pyproject.toml, a mypy section in setup.cfg, or a manifest of a statically typed language.
- Recommendation: Enable a static type checker (for example mypy or Pyright for Python, or TypeScript's strict mode) and run it in CI.
