# RepoAudit 0.1.0 - repository hygiene report

| Summary | Value |
| --- | --- |
| Target | repo |
| VCS | none |
| Report schema | 1\.0 |
| Scan | complete |
| Score | 0/100 |
| Upper bound | 0 |
| Inconclusive points | 0 |
| Rules | 34 total, 0 pass, 34 fail, 0 inconclusive |

## Categories

| Category | Score | Upper bound | Pass | Fail | Inconclusive |
| --- | --- | --- | --- | --- | --- |
| Documentation | 0/20 | 0 | 0 | 7 | 0 |
| Repository structure | 0/15 | 0 | 0 | 6 | 0 |
| Testing | 0/20 | 0 | 0 | 5 | 0 |
| CI/CD | 0/15 | 0 | 0 | 5 | 0 |
| Security hygiene | 0/20 | 0 | 0 | 5 | 0 |
| Maintainability | 0/10 | 0 | 0 | 6 | 0 |

## Rules

| ID | Rule | Status | Points | Basis | Summary | Evidence | Unavailable |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DOC\-001 | README file present at root | fail | 0/4 | evidence\_absent | No README file was found at the repository root\. |  |  |
| DOC\-002 | README has substantive content | fail | 0/2 | prerequisite\_failed | Prerequisite DOC\-001 is not satisfied\. |  |  |
| DOC\-003 | README documents installation | fail | 0/3 | prerequisite\_failed | Prerequisite DOC\-001 is not satisfied\. |  |  |
| DOC\-004 | README documents usage | fail | 0/3 | prerequisite\_failed | Prerequisite DOC\-001 is not satisfied\. |  |  |
| DOC\-005 | License file present with content | fail | 0/4 | evidence\_absent | No license file was found at the repository root\. |  |  |
| DOC\-006 | Changelog present | fail | 0/2 | evidence\_absent | No non\-empty changelog was found in the root or docs/\. |  |  |
| DOC\-007 | Contribution guide present | fail | 0/2 | evidence\_absent | No non\-empty contribution guide was found in the root, docs/ or \.github/\. |  |  |
| STR\-001 | Git ignore file defines patterns | fail | 0/3 | evidence\_absent | No \.gitignore file was found at the repository root\. |  |  |
| STR\-002 | Project manifest present at root | fail | 0/4 | evidence\_absent | No project manifest was found at the repository root\. |  |  |
| STR\-003 | Git attributes file defines rules | fail | 0/2 | evidence\_absent | No \.gitattributes file was found at the repository root\. |  |  |
| STR\-004 | No files larger than 10 MiB | fail | 0/2 | no\_subject | The repository contains no files\. |  |  |
| STR\-005 | File names are portable across platforms | fail | 0/2 | no\_subject | The repository contains no entries\. |  |  |
| STR\-006 | Root directory is not cluttered | fail | 0/2 | no\_subject | The repository root contains no non\-hidden files\. |  |  |
| TST\-001 | Test files present | fail | 0/6 | evidence\_absent | No test files were found\. |  |  |
| TST\-002 | Test\-to\-source file ratio of at least 10 percent | fail | 0/4 | threshold\_not\_met | 0 test file\(s\) for 0 non\-test source file\(s\); at least 1 required\. |  |  |
| TST\-003 | Test runner configuration present | fail | 0/4 | evidence\_absent | No test runner configuration was found\. |  |  |
| TST\-004 | CI runs automated tests | fail | 0/4 | prerequisite\_failed | Prerequisite CI\-001 is not satisfied\. |  |  |
| TST\-005 | Test coverage measurement configured | fail | 0/2 | evidence\_absent | No test coverage configuration was found\. |  |  |
| CI\-001 | CI configuration present | fail | 0/5 | evidence\_absent | No non\-empty CI configuration file was found\. |  |  |
| CI\-002 | CI runs static analysis | fail | 0/3 | prerequisite\_failed | Prerequisite CI\-001 is not satisfied\. |  |  |
| CI\-003 | CI action references pinned to commit SHAs | fail | 0/3 | prerequisite\_failed | Prerequisite CI\-001 is not satisfied\. |  |  |
| CI\-004 | CI does not pipe remote scripts into a shell | fail | 0/2 | prerequisite\_failed | Prerequisite CI\-001 is not satisfied\. |  |  |
| CI\-005 | Build or release automation present | fail | 0/2 | prerequisite\_failed | Prerequisite CI\-001 is not satisfied\. |  |  |
| SEC\-001 | Security policy present | fail | 0/4 | evidence\_absent | No non\-empty security policy was found in the root, docs/ or \.github/\. |  |  |
| SEC\-002 | No potential secrets detected | fail | 0/8 | no\_subject | The repository contains no text files\. |  |  |
| SEC\-003 | No sensitive files present | fail | 0/4 | no\_subject | The repository contains no files\. |  |  |
| SEC\-004 | Git ignore file excludes environment files | fail | 0/2 | prerequisite\_failed | Prerequisite STR\-001 is not satisfied\. |  |  |
| SEC\-005 | Dependency update automation configured | fail | 0/2 | evidence\_absent | No dependency update automation configuration was found\. |  |  |
| MNT\-001 | Linter or formatter configured | fail | 0/3 | evidence\_absent | No linter or formatter configuration was found\. |  |  |
| MNT\-002 | EditorConfig present | fail | 0/1 | evidence\_absent | No non\-empty \.editorconfig file was found at the repository root\. |  |  |
| MNT\-003 | Pre\-commit hook framework configured | fail | 0/1 | evidence\_absent | No pre\-commit hook configuration was found\. |  |  |
| MNT\-004 | Dependency lockfile present | fail | 0/2 | evidence\_absent | No lockfile or fully pinned requirements file was found\. |  |  |
| MNT\-005 | No source file exceeds 1,000 lines | fail | 0/2 | no\_subject | The repository contains no source files\. |  |  |
| MNT\-006 | Static type checking configured | fail | 0/1 | evidence\_absent | No static type checker configuration was found\. |  |  |

## Findings

| ID | Rule | Severity | Confidence | Path | Line | Code | Finding |
| --- | --- | --- | --- | --- | --- | --- | --- |
| F0001 | DOC\-001 | medium | deterministic |  |  | DOC\-001\.missing | No README file at the repository root\. |
| F0002 | DOC\-002 | low | heuristic |  |  | DOC\-002\.prerequisite | Prerequisite DOC\-001 is not satisfied\. |
| F0003 | DOC\-003 | low | heuristic |  |  | DOC\-003\.prerequisite | Prerequisite DOC\-001 is not satisfied\. |
| F0004 | DOC\-004 | low | heuristic |  |  | DOC\-004\.prerequisite | Prerequisite DOC\-001 is not satisfied\. |
| F0005 | DOC\-005 | medium | deterministic |  |  | DOC\-005\.missing | No license file at the repository root\. |
| F0006 | DOC\-006 | low | deterministic |  |  | DOC\-006\.missing | No non\-empty changelog in the root or docs/\. |
| F0007 | DOC\-007 | low | deterministic |  |  | DOC\-007\.missing | No non\-empty contribution guide in the root, docs/ or \.github/\. |
| F0008 | STR\-001 | medium | deterministic |  |  | STR\-001\.missing | No \.gitignore file at the repository root\. |
| F0009 | STR\-002 | medium | deterministic |  |  | STR\-002\.missing | No project manifest at the repository root\. |
| F0010 | STR\-003 | low | deterministic |  |  | STR\-003\.missing | No \.gitattributes file at the repository root\. |
| F0011 | STR\-004 | info | deterministic |  |  | STR\-004\.no\-subject | No files to check\. |
| F0012 | STR\-005 | info | deterministic |  |  | STR\-005\.no\-subject | No names to check\. |
| F0013 | STR\-006 | info | deterministic |  |  | STR\-006\.no\-subject | No non\-hidden files in the repository root\. |
| F0014 | TST\-001 | medium | heuristic |  |  | TST\-001\.missing | No test files in the repository\. |
| F0015 | TST\-002 | low | heuristic |  |  | TST\-002\.low\-ratio | T=0, S=0; at least 1 test file\(s\) required\. |
| F0016 | TST\-003 | low | heuristic |  |  | TST\-003\.missing | No test runner configuration in the repository root\. |
| F0017 | TST\-004 | medium | heuristic |  |  | TST\-004\.prerequisite | Prerequisite CI\-001 is not satisfied\. |
| F0018 | TST\-005 | low | heuristic |  |  | TST\-005\.missing | No coverage configuration or coverage command found\. |
| F0019 | CI\-001 | medium | deterministic |  |  | CI\-001\.missing | No non\-empty CI configuration file\. |
| F0020 | CI\-002 | low | heuristic |  |  | CI\-002\.prerequisite | Prerequisite CI\-001 is not satisfied\. |
| F0021 | CI\-003 | medium | heuristic |  |  | CI\-003\.prerequisite | Prerequisite CI\-001 is not satisfied\. |
| F0022 | CI\-004 | medium | heuristic |  |  | CI\-004\.prerequisite | Prerequisite CI\-001 is not satisfied\. |
| F0023 | CI\-005 | low | heuristic |  |  | CI\-005\.prerequisite | Prerequisite CI\-001 is not satisfied\. |
| F0024 | SEC\-001 | medium | deterministic |  |  | SEC\-001\.missing | No non\-empty security policy in the root, docs/ or \.github/\. |
| F0025 | SEC\-002 | info | heuristic |  |  | SEC\-002\.no\-subject | No text files to scan\. |
| F0026 | SEC\-003 | info | heuristic |  |  | SEC\-003\.no\-subject | No files to check\. |
| F0027 | SEC\-004 | low | deterministic |  |  | SEC\-004\.prerequisite | Prerequisite STR\-001 is not satisfied\. |
| F0028 | SEC\-005 | low | deterministic |  |  | SEC\-005\.missing | No Dependabot or Renovate configuration\. |
| F0029 | MNT\-001 | low | deterministic |  |  | MNT\-001\.missing | No linter or formatter configuration in the repository root\. |
| F0030 | MNT\-002 | info | deterministic |  |  | MNT\-002\.missing | No non\-empty \.editorconfig at the repository root\. |
| F0031 | MNT\-003 | info | deterministic |  |  | MNT\-003\.missing | No pre\-commit, lefthook or husky configuration\. |
| F0032 | MNT\-004 | low | heuristic |  |  | MNT\-004\.missing | No lockfile or fully pinned requirements file at the repository root\. |
| F0033 | MNT\-005 | info | deterministic |  |  | MNT\-005\.no\-subject | No source files to check\. |
| F0034 | MNT\-006 | info | heuristic |  |  | MNT\-006\.missing | No type checker configuration or typed\-language manifest\. |

## Recommendations

1. \[SEC\-002, 8 points\] Remove the potential secret from the repository, rotate the credential, and purge it from version\-control history if it was ever committed\.
2. \[TST\-001, 6 points\] Add automated tests in a dedicated tests/ directory using the standard test framework for the project's language\.
3. \[CI\-001, 5 points\] Add a continuous integration workflow that runs on every push and pull request\.
4. \[DOC\-001, 4 points\] Add a README file at the repository root that explains what the project does, how to install it and how to use it\.
5. \[DOC\-005, 4 points\] Add a LICENSE file containing the full text of the project's license\.
6. \[STR\-002, 4 points\] Add a standard project manifest \(for example pyproject\.toml, package\.json, Cargo\.toml or go\.mod\) that declares metadata and dependencies\.
7. \[TST\-002, 4 points\] Increase test coverage of the code base by adding test modules for untested source modules\.
8. \[TST\-003, 4 points\] Configure the test runner explicitly \(for example \[tool\.pytest\.ini\_options\] in pyproject\.toml\) so tests run consistently for every contributor\.
9. \[TST\-004, 4 points\] Add a CI step that runs the full automated test suite on every push and pull request\.
10. \[SEC\-001, 4 points\] Add a SECURITY\.md describing supported versions and how to report vulnerabilities privately\.
11. \[SEC\-003, 4 points\] Remove private keys, credential stores and environment files from the repository, rotate any exposed credentials, and add the patterns to \.gitignore\.
12. \[DOC\-003, 3 points\] Add an 'Installation' section to the README describing supported platforms, prerequisites and installation commands\.
13. \[DOC\-004, 3 points\] Add a 'Usage' section to the README with at least one runnable example\.
14. \[STR\-001, 3 points\] Add a \.gitignore file that excludes build outputs, caches, virtual environments and local configuration\.
15. \[CI\-002, 3 points\] Run a linter, formatter check or type checker in CI\.
16. \[CI\-003, 3 points\] Pin every third\-party action to a full 40\-character commit SHA and record the version in a trailing comment; let dependency\-update automation propose updates\.
17. \[MNT\-001, 3 points\] Configure a linter and formatter \(for example Ruff, ESLint with Prettier, golangci\-lint or rustfmt\) and commit the configuration\.
18. \[DOC\-002, 2 points\] Expand the README with a project description, installation steps, usage examples and links to further documentation\.
19. \[DOC\-006, 2 points\] Add a CHANGELOG file that records notable changes for each release\.
20. \[DOC\-007, 2 points\] Add a CONTRIBUTING file describing how to set up a development environment, run tests and submit changes\.
21. \[STR\-003, 2 points\] Add a \.gitattributes file that normalizes line endings \(for example '\* text=auto eol=lf'\) and marks binary files\.
22. \[STR\-004, 2 points\] Remove large files from the repository or store them with a dedicated large\-file mechanism such as Git LFS or release assets\.
23. \[STR\-005, 2 points\] Rename files so they are valid and distinct on Windows, macOS and Linux\.
24. \[STR\-006, 2 points\] Move auxiliary files from the repository root into dedicated directories such as docs/, scripts/ or config/\.
25. \[TST\-005, 2 points\] Measure test coverage \(for example with coverage\.py or the coverage option of your test runner\) and report it in CI\.
26. \[CI\-004, 2 points\] Download scripts to a file, verify a checksum or signature, then execute them; prefer pinned, versioned installers or actions\.
27. \[CI\-005, 2 points\] Automate building distributable artifacts \(and, where applicable, publishing releases\) in CI\.
28. \[SEC\-004, 2 points\] Add '\.env' \(and related patterns such as '\.env\.\*'\) to \.gitignore so local environment files are never committed; keep a committed '\.env\.example' instead\.
29. \[SEC\-005, 2 points\] Enable automated dependency updates \(for example Dependabot or Renovate\) so vulnerable dependencies are upgraded promptly\.
30. \[MNT\-004, 2 points\] Commit a lockfile \(or fully pinned requirements\) so builds resolve the same dependency versions\.
31. \[MNT\-005, 2 points\] Split very long source files into smaller, cohesive modules\.
32. \[MNT\-002, 1 points\] Add an \.editorconfig file to keep indentation, encoding and line endings consistent across editors\.
33. \[MNT\-003, 1 points\] Configure pre\-commit hooks \(for example with pre\-commit\) that run formatting and lint checks before each commit\.
34. \[MNT\-006, 1 points\] Enable a static type checker \(for example mypy or Pyright for Python, or TypeScript's strict mode\) and run it in CI\.

## Scan details

| Statistic | Count |
| --- | --- |
| directories\_listed | 1 |
| files\_seen | 0 |
| files\_read | 0 |
| bytes\_read | 0 |
| binary\_files | 0 |
| links\_skipped | 0 |
| special\_files\_skipped | 0 |
| directories\_excluded | 0 |

### Limits

| Limit | Value |
| --- | --- |
| max\_depth | 32 |
| max\_entries | 50000 |
| max\_directory\_entries | 10000 |
| max\_file\_bytes | 2097152 |
| max\_total\_read\_bytes | 67108864 |
| binary\_sniff\_bytes | 8192 |
| max\_secret\_hits\_per\_file | 100 |
| max\_findings\_per\_rule | 50 |
| max\_evidence\_items | 20 |
| max\_listed\_skips | 500 |
| large\_file\_bytes | 10485760 |
| max\_source\_lines | 1000 |

### Exclusions (0)

None.

### Skips (0 shown of 0)

None.

### Diagnostics (0)

None.

## Limitations

- L1\. Heuristics can produce false positives and false negatives\.
- L2\. Secret detection covers only the documented patterns\.
- L3\. The scan covers the working tree, including untracked and ignored files, and excludes Git history and the index\.
- L4\. CI inspection uses line patterns\. YAML structure and workflow execution are outside its scope\.
- L5\. Directory\-name exclusions can omit legitimate source directories\.
- L6\. Only the documented filename and test conventions are recognized\.
- L7\. Content reachable only through links is outside the scan\.
- L8\. Binary files are outside content inspection\. Unsupported encodings provide raw\-byte secret matching and line counts only\.
- L16\. Filenames appear in escaped form and can disclose secrets embedded in names\.

## Disclaimer

This score reflects conformance to RepoAudit's documented hygiene rules only. It is not a measure of software quality, correctness or security. Security-related results are heuristic signals, not verified vulnerabilities; a passing result does not prove the absence of secrets or vulnerabilities.
