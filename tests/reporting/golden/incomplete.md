# RepoAudit 0.1.0 - repository hygiene report

| Summary | Value |
| --- | --- |
| Target | repo |
| VCS | none |
| Report schema | 1\.0 |
| Scan | INCOMPLETE \(permission\_denied\) |
| Score | 90/100 |
| Upper bound | 100 |
| Inconclusive points | 10 |
| Rules | 34 total, 32 pass, 0 fail, 2 inconclusive |

## Categories

| Category | Score | Upper bound | Pass | Fail | Inconclusive |
| --- | --- | --- | --- | --- | --- |
| Documentation | 20/20 | 20 | 7 | 0 | 0 |
| Repository structure | 15/15 | 15 | 6 | 0 | 0 |
| Testing | 20/20 | 20 | 5 | 0 | 0 |
| CI/CD | 15/15 | 15 | 5 | 0 | 0 |
| Security hygiene | 12/20 | 20 | 4 | 0 | 1 |
| Maintainability | 8/10 | 10 | 5 | 0 | 1 |

## Rules

| ID | Rule | Status | Points | Basis | Summary | Evidence | Unavailable |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DOC\-001 | README file present at root | pass | 4/4 | evidence\_found | A README file is present at the repository root\. | README\.md |  |
| DOC\-002 | README has substantive content | pass | 2/2 | evidence\_found | The README contains 401 non\-whitespace characters\. | README\.md |  |
| DOC\-003 | README documents installation | pass | 3/3 | evidence\_found | The README has a heading about installation\. | README\.md |  |
| DOC\-004 | README documents usage | pass | 3/3 | evidence\_found | The README has a heading about usage\. | README\.md |  |
| DOC\-005 | License file present with content | pass | 4/4 | evidence\_found | A license file with content is present\. | LICENSE |  |
| DOC\-006 | Changelog present | pass | 2/2 | evidence\_found | A changelog is present\. | CHANGELOG\.md |  |
| DOC\-007 | Contribution guide present | pass | 2/2 | evidence\_found | A contribution guide is present\. | CONTRIBUTING\.md |  |
| STR\-001 | Git ignore file defines patterns | pass | 3/3 | evidence\_found | The \.gitignore file defines patterns\. | \.gitignore |  |
| STR\-002 | Project manifest present at root | pass | 4/4 | evidence\_found | A project manifest is present at the repository root\. | pyproject\.toml |  |
| STR\-003 | Git attributes file defines rules | pass | 2/2 | evidence\_found | The \.gitattributes file defines rules\. | \.gitattributes |  |
| STR\-004 | No files larger than 10 MiB | pass | 2/2 | no\_violation | No file exceeds 10485760 bytes\. |  |  |
| STR\-005 | File names are portable across platforms | pass | 2/2 | no\_violation | All file names are portable\. |  |  |
| STR\-006 | Root directory is not cluttered | pass | 2/2 | within\_threshold | The repository root contains 7 non\-hidden file\(s\)\. |  |  |
| TST\-001 | Test files present | pass | 6/6 | evidence\_found | 1 test file\(s\) found\. | tests/test\_core\.py |  |
| TST\-002 | Test\-to\-source file ratio of at least 10 percent | pass | 4/4 | within\_threshold | 1 test file\(s\) for 3 non\-test source file\(s\); at least 1 required\. |  |  |
| TST\-003 | Test runner configuration present | pass | 4/4 | evidence\_found | Test runner configuration is present\. | pyproject\.toml |  |
| TST\-004 | CI runs automated tests | pass | 4/4 | evidence\_found | A test\-command pattern was found in CI files\. | \.github/workflows/ci\.yml |  |
| TST\-005 | Test coverage measurement configured | pass | 2/2 | evidence\_found | Test coverage measurement is configured\. | \.github/workflows/ci\.yml, pyproject\.toml |  |
| CI\-001 | CI configuration present | pass | 5/5 | evidence\_found | CI configuration is present\. | \.github/workflows/ci\.yml |  |
| CI\-002 | CI runs static analysis | pass | 3/3 | evidence\_found | A static\-analysis command pattern was found in CI files\. | \.github/workflows/ci\.yml |  |
| CI\-003 | CI action references pinned to commit SHAs | pass | 3/3 | no\_violation | No unpinned action reference\(s\) found in CI files\. | \.github/workflows/ci\.yml |  |
| CI\-004 | CI does not pipe remote scripts into a shell | pass | 2/2 | no\_violation | No pipe\-to\-shell command\(s\) found in CI files\. | \.github/workflows/ci\.yml |  |
| CI\-005 | Build or release automation present | pass | 2/2 | evidence\_found | A build or release configuration or command pattern was found\. | \.github/workflows/ci\.yml |  |
| SEC\-001 | Security policy present | pass | 4/4 | evidence\_found | A security policy is present\. | SECURITY\.md |  |
| SEC\-002 | No potential secrets detected | inconclusive | 0/8 | evidence\_not\_inspectable | No potential secret was found in the inspected files, but the scan was incomplete\. |  | permission\_denied |
| SEC\-003 | No sensitive files present | pass | 4/4 | no\_violation | No sensitive files were found\. |  |  |
| SEC\-004 | Git ignore file excludes environment files | pass | 2/2 | evidence\_found | The \.gitignore file excludes environment files\. | \.gitignore |  |
| SEC\-005 | Dependency update automation configured | pass | 2/2 | evidence\_found | Dependency update automation is configured\. | \.github/dependabot\.yml |  |
| MNT\-001 | Linter or formatter configured | pass | 3/3 | evidence\_found | A linter or formatter is configured\. | pyproject\.toml |  |
| MNT\-002 | EditorConfig present | pass | 1/1 | evidence\_found | An EditorConfig file is present\. | \.editorconfig |  |
| MNT\-003 | Pre\-commit hook framework configured | pass | 1/1 | evidence\_found | A pre\-commit hook framework is configured\. | \.pre\-commit\-config\.yaml |  |
| MNT\-004 | Dependency lockfile present | pass | 2/2 | evidence\_found | Dependency versions are locked\. | uv\.lock |  |
| MNT\-005 | No source file exceeds 1,000 lines | inconclusive | 0/2 | evidence\_not\_inspectable | The evidence for this rule could not be fully inspected\. |  | permission\_denied |
| MNT\-006 | Static type checking configured | pass | 1/1 | evidence\_found | Static type checking is configured\. | pyproject\.toml |  |

## Findings

None.

## Recommendations

1. \[SEC\-002, 8 points\] Remove the potential secret from the repository, rotate the credential, and purge it from version\-control history if it was ever committed\.
2. \[MNT\-005, 2 points\] Split very long source files into smaller, cohesive modules\.

## Scan details

| Statistic | Count |
| --- | --- |
| directories\_listed | 6 |
| files\_seen | 17 |
| files\_read | 16 |
| bytes\_read | 2032 |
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

### Skips (1 shown of 1)

| Path | Reason | Detail |
| --- | --- | --- |
| src/demo/extra\.py | permission\_denied | EACCES |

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
- Some evidence could not be inspected\. The score is a lower bound\.

## Disclaimer

This score reflects conformance to RepoAudit's documented hygiene rules only. It is not a measure of software quality, correctness or security. Security-related results are heuristic signals, not verified vulnerabilities; a passing result does not prove the absence of secrets or vulnerabilities.
