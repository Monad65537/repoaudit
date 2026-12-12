# RepoAudit 0.1.0 - repository hygiene report

| Summary | Value |
| --- | --- |
| Target | repo |
| VCS | none |
| Report schema | 1\.0 |
| Scan | complete |
| Score | 45/100 |
| Upper bound | 45 |
| Inconclusive points | 0 |
| Rules | 34 total, 14 pass, 20 fail, 0 inconclusive |

## Categories

| Category | Score | Upper bound | Pass | Fail | Inconclusive |
| --- | --- | --- | --- | --- | --- |
| Documentation | 11/20 | 11 | 4 | 3 | 0 |
| Repository structure | 13/15 | 13 | 5 | 1 | 0 |
| Testing | 10/20 | 10 | 2 | 3 | 0 |
| CI/CD | 8/15 | 8 | 2 | 3 | 0 |
| Security hygiene | 0/20 | 0 | 0 | 5 | 0 |
| Maintainability | 3/10 | 3 | 1 | 5 | 0 |

## Rules

| ID | Rule | Status | Points | Basis | Summary | Evidence | Unavailable |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DOC\-001 | README file present at root | pass | 4/4 | evidence\_found | A README file is present at the repository root\. | README\.md |  |
| DOC\-002 | README has substantive content | pass | 2/2 | evidence\_found | The README contains 394 non\-whitespace characters\. | README\.md |  |
| DOC\-003 | README documents installation | pass | 3/3 | evidence\_found | The README has a heading about installation\. | README\.md |  |
| DOC\-004 | README documents usage | fail | 0/3 | evidence\_absent | No README heading about usage was found\. |  |  |
| DOC\-005 | License file present with content | fail | 0/4 | evidence\_absent | No license file was found at the repository root\. |  |  |
| DOC\-006 | Changelog present | pass | 2/2 | evidence\_found | A changelog is present\. | CHANGELOG\.md |  |
| DOC\-007 | Contribution guide present | fail | 0/2 | evidence\_absent | No non\-empty contribution guide was found in the root, docs/ or \.github/\. |  |  |
| STR\-001 | Git ignore file defines patterns | pass | 3/3 | evidence\_found | The \.gitignore file defines patterns\. | \.gitignore |  |
| STR\-002 | Project manifest present at root | pass | 4/4 | evidence\_found | A project manifest is present at the repository root\. | pyproject\.toml |  |
| STR\-003 | Git attributes file defines rules | fail | 0/2 | evidence\_absent | No \.gitattributes file was found at the repository root\. |  |  |
| STR\-004 | No files larger than 10 MiB | pass | 2/2 | no\_violation | No file exceeds 10485760 bytes\. |  |  |
| STR\-005 | File names are portable across platforms | pass | 2/2 | no\_violation | All file names are portable\. |  |  |
| STR\-006 | Root directory is not cluttered | pass | 2/2 | within\_threshold | The repository root contains 3 non\-hidden file\(s\)\. |  |  |
| TST\-001 | Test files present | pass | 6/6 | evidence\_found | 1 test file\(s\) found\. | tests/test\_main\.py |  |
| TST\-002 | Test\-to\-source file ratio of at least 10 percent | fail | 0/4 | threshold\_not\_met | 1 test file\(s\) for 11 non\-test source file\(s\); at least 2 required\. |  |  |
| TST\-003 | Test runner configuration present | fail | 0/4 | evidence\_absent | No test runner configuration was found\. |  |  |
| TST\-004 | CI runs automated tests | pass | 4/4 | evidence\_found | A test\-command pattern was found in CI files\. | \.github/workflows/ci\.yml |  |
| TST\-005 | Test coverage measurement configured | fail | 0/2 | evidence\_absent | No test coverage configuration was found\. |  |  |
| CI\-001 | CI configuration present | pass | 5/5 | evidence\_found | CI configuration is present\. | \.github/workflows/ci\.yml |  |
| CI\-002 | CI runs static analysis | pass | 3/3 | evidence\_found | A static\-analysis command pattern was found in CI files\. | \.github/workflows/ci\.yml |  |
| CI\-003 | CI action references pinned to commit SHAs | fail | 0/3 | violation\_found | 1 unpinned action reference\(s\) found in CI files\. |  |  |
| CI\-004 | CI does not pipe remote scripts into a shell | fail | 0/2 | violation\_found | 1 pipe\-to\-shell command\(s\) found in CI files\. |  |  |
| CI\-005 | Build or release automation present | fail | 0/2 | evidence\_absent | No build or release automation was found\. |  |  |
| SEC\-001 | Security policy present | fail | 0/4 | evidence\_absent | No non\-empty security policy was found in the root, docs/ or \.github/\. |  |  |
| SEC\-002 | No potential secrets detected | fail | 0/8 | violation\_found | 1 potential secret\(s\) found\. |  |  |
| SEC\-003 | No sensitive files present | fail | 0/4 | violation\_found | 1 sensitive file\(s\) found\. |  |  |
| SEC\-004 | Git ignore file excludes environment files | fail | 0/2 | evidence\_absent | The \.gitignore file does not exclude environment files\. |  |  |
| SEC\-005 | Dependency update automation configured | fail | 0/2 | evidence\_absent | No dependency update automation configuration was found\. |  |  |
| MNT\-001 | Linter or formatter configured | pass | 3/3 | evidence\_found | A linter or formatter is configured\. | pyproject\.toml |  |
| MNT\-002 | EditorConfig present | fail | 0/1 | evidence\_absent | No non\-empty \.editorconfig file was found at the repository root\. |  |  |
| MNT\-003 | Pre\-commit hook framework configured | fail | 0/1 | evidence\_absent | No pre\-commit hook configuration was found\. |  |  |
| MNT\-004 | Dependency lockfile present | fail | 0/2 | evidence\_absent | No lockfile or fully pinned requirements file was found\. |  |  |
| MNT\-005 | No source file exceeds 1,000 lines | fail | 0/2 | violation\_found | 1 source file\(s\) exceed 1000 lines\. |  |  |
| MNT\-006 | Static type checking configured | fail | 0/1 | evidence\_absent | No static type checker configuration was found\. |  |  |

## Findings

| ID | Rule | Severity | Confidence | Path | Line | Code | Finding |
| --- | --- | --- | --- | --- | --- | --- | --- |
| F0001 | DOC\-004 | low | heuristic | README\.md |  | DOC\-004\.missing | README has no heading about usage\. |
| F0002 | DOC\-005 | medium | deterministic |  |  | DOC\-005\.missing | No license file at the repository root\. |
| F0003 | DOC\-007 | low | deterministic |  |  | DOC\-007\.missing | No non\-empty contribution guide in the root, docs/ or \.github/\. |
| F0004 | STR\-003 | low | deterministic |  |  | STR\-003\.missing | No \.gitattributes file at the repository root\. |
| F0005 | TST\-002 | low | heuristic |  |  | TST\-002\.low\-ratio | T=1, S=11; at least 2 test file\(s\) required\. |
| F0006 | TST\-003 | low | heuristic |  |  | TST\-003\.missing | No test runner configuration in the repository root\. |
| F0007 | TST\-005 | low | heuristic |  |  | TST\-005\.missing | No coverage configuration or coverage command found\. |
| F0008 | CI\-003 | medium | heuristic | \.github/workflows/ci\.yml | 1 | CI\-003\.unpinned\-action | Action reference is not pinned to a commit SHA\. |
| F0009 | CI\-004 | medium | heuristic | \.github/workflows/ci\.yml | 4 | CI\-004\.pipe\-to\-shell | Remote script is piped into a shell\. |
| F0010 | CI\-005 | low | heuristic |  |  | CI\-005\.missing | No build or release step in CI and no release configuration\. |
| F0011 | SEC\-001 | medium | deterministic |  |  | SEC\-001\.missing | No non\-empty security policy in the root, docs/ or \.github/\. |
| F0012 | SEC\-002 | high | heuristic | config/settings\.py | 1 | SEC\-002\.aws\-access\-key\-id | Potential secret \(AWS access key ID\)\. |
| F0013 | SEC\-003 | high | heuristic | \.env |  | SEC\-003\.sensitive\-file | File name indicates sensitive content\. |
| F0014 | SEC\-004 | low | deterministic | \.gitignore |  | SEC\-004\.missing | No \.env pattern in \.gitignore\. |
| F0015 | SEC\-005 | low | deterministic |  |  | SEC\-005\.missing | No Dependabot or Renovate configuration\. |
| F0016 | MNT\-002 | info | deterministic |  |  | MNT\-002\.missing | No non\-empty \.editorconfig at the repository root\. |
| F0017 | MNT\-003 | info | deterministic |  |  | MNT\-003\.missing | No pre\-commit, lefthook or husky configuration\. |
| F0018 | MNT\-004 | low | heuristic |  |  | MNT\-004\.missing | No lockfile or fully pinned requirements file at the repository root\. |
| F0019 | MNT\-005 | low | deterministic | src/app/big\.py |  | MNT\-005\.long\-file | File has 1200 lines\. |
| F0020 | MNT\-006 | info | heuristic |  |  | MNT\-006\.missing | No type checker configuration or typed\-language manifest\. |

## Recommendations

1. \[SEC\-002, 8 points\] Remove the potential secret from the repository, rotate the credential, and purge it from version\-control history if it was ever committed\.
2. \[DOC\-005, 4 points\] Add a LICENSE file containing the full text of the project's license\.
3. \[TST\-002, 4 points\] Increase test coverage of the code base by adding test modules for untested source modules\.
4. \[TST\-003, 4 points\] Configure the test runner explicitly \(for example \[tool\.pytest\.ini\_options\] in pyproject\.toml\) so tests run consistently for every contributor\.
5. \[SEC\-001, 4 points\] Add a SECURITY\.md describing supported versions and how to report vulnerabilities privately\.
6. \[SEC\-003, 4 points\] Remove private keys, credential stores and environment files from the repository, rotate any exposed credentials, and add the patterns to \.gitignore\.
7. \[DOC\-004, 3 points\] Add a 'Usage' section to the README with at least one runnable example\.
8. \[CI\-003, 3 points\] Pin every third\-party action to a full 40\-character commit SHA and record the version in a trailing comment; let dependency\-update automation propose updates\.
9. \[DOC\-007, 2 points\] Add a CONTRIBUTING file describing how to set up a development environment, run tests and submit changes\.
10. \[STR\-003, 2 points\] Add a \.gitattributes file that normalizes line endings \(for example '\* text=auto eol=lf'\) and marks binary files\.
11. \[TST\-005, 2 points\] Measure test coverage \(for example with coverage\.py or the coverage option of your test runner\) and report it in CI\.
12. \[CI\-004, 2 points\] Download scripts to a file, verify a checksum or signature, then execute them; prefer pinned, versioned installers or actions\.
13. \[CI\-005, 2 points\] Automate building distributable artifacts \(and, where applicable, publishing releases\) in CI\.
14. \[SEC\-004, 2 points\] Add '\.env' \(and related patterns such as '\.env\.\*'\) to \.gitignore so local environment files are never committed; keep a committed '\.env\.example' instead\.
15. \[SEC\-005, 2 points\] Enable automated dependency updates \(for example Dependabot or Renovate\) so vulnerable dependencies are upgraded promptly\.
16. \[MNT\-004, 2 points\] Commit a lockfile \(or fully pinned requirements\) so builds resolve the same dependency versions\.
17. \[MNT\-005, 2 points\] Split very long source files into smaller, cohesive modules\.
18. \[MNT\-002, 1 points\] Add an \.editorconfig file to keep indentation, encoding and line endings consistent across editors\.
19. \[MNT\-003, 1 points\] Configure pre\-commit hooks \(for example with pre\-commit\) that run formatting and lint checks before each commit\.
20. \[MNT\-006, 1 points\] Enable a static type checker \(for example mypy or Pyright for Python, or TypeScript's strict mode\) and run it in CI\.

## Scan details

| Statistic | Count |
| --- | --- |
| directories\_listed | 7 |
| files\_seen | 18 |
| files\_read | 18 |
| bytes\_read | 7945 |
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
