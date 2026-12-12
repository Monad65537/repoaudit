# RepoAudit

RepoAudit is a deterministic, offline command-line tool that statically audits the
hygiene of a local repository. It checks the repository against a fixed catalog of 34
documented rules worth 100 points and reports the result as text, JSON or Markdown.

RepoAudit reads the repository as untrusted, read-only input. It never executes
repository code, scripts or hooks, never invokes Git, never follows links and never
accesses the network. It has no third-party runtime dependencies.

> **Status: 0.1.0 alpha, published on 2026-12-12 as a GitHub pre-release.** Install it from
> the wheel attached to the [v0.1.0 release](https://github.com/Monad65537/repoaudit/releases/tag/v0.1.0). RepoAudit is not published on PyPI.

## Use Cases

- Review a repository before publishing it or handing it over: documentation, license,
  tests, CI, dependency automation and basic security hygiene.
- Gate a CI pipeline on a minimum hygiene score with `--fail-under`.
- Produce a reproducible, machine-readable record of repository hygiene (JSON with a
  versioned schema) or a Markdown report for review.

## Features

- 34 rules in six categories, each with a fixed weight, documented evidence and a
  recommendation ([docs/RULES.md](https://github.com/Monad65537/repoaudit/blob/main/docs/RULES.md)).
- Three result statuses: `pass`, `fail` and `inconclusive`. Missing evidence is never
  scored as a pass.
- A lower score and an upper bound, so an incomplete scan is visible in the result.
- Detection of 13 potential-secret patterns that reports only the pattern ID and line,
  never the matched value.
- Byte-identical reports for identical inputs, independent of hash seed, locale, console
  encoding, file-system order and modification times.
- Bounded work: depth, entry, file-size and total-read limits.

## Requirements

- CPython 3.12 or newer.
- Verified on Windows Server 2025 (x64), Ubuntu 26.04 (x86_64) and macOS 26 (arm64) with
  Python 3.12, 3.13 and 3.14 (see [Platform Verification](#platform-verification)).
- On Linux and macOS, RepoAudit requires the descriptor-relative file-system primitives
  (`os.open` with `dir_fd`, `O_NOFOLLOW`, `O_DIRECTORY`); a POSIX platform without them is
  refused with exit code 2.

## Installation

RepoAudit is not published on PyPI. **Do not run `pip install repoaudit`:** that name on
PyPI belongs to an unrelated project, so the command installs a different package. Use one
of the following methods.

From the wheel attached to the [v0.1.0 release](https://github.com/Monad65537/repoaudit/releases/tag/v0.1.0) (Python 3.12 or newer):

```sh
python -m pip install https://github.com/Monad65537/repoaudit/releases/download/v0.1.0/repoaudit-0.1.0-py3-none-any.whl
repoaudit --version
```

The release also provides the sdist and `SHA256SUMS.txt`; to verify a downloaded file
first, run `sha256sum -c SHA256SUMS.txt` and install the local wheel. Installing into a
virtual environment is recommended.

From a Git checkout, for development (requires [uv](https://docs.astral.sh/uv/)):

```sh
uv sync --locked
uv run repoaudit --version
```

This creates the project-local `.venv/` with the development tools (pytest, Ruff and
jsonschema).

From a locally built wheel, for use without the development tools:

```sh
uv build --build-constraints .github/build-constraints.txt --require-hashes --out-dir dist
python -m venv .repoaudit-env
.repoaudit-env/bin/python -m pip install dist/repoaudit-0.1.0-py3-none-any.whl
.repoaudit-env/bin/repoaudit --version
```

On Windows, use `.repoaudit-env\Scripts\python.exe` and `.repoaudit-env\Scripts\repoaudit.exe`.
The wheel declares no dependencies; RepoAudit uses only the Python standard library.

## Usage

```sh
repoaudit --help
repoaudit scan PATH
repoaudit scan PATH --format json
repoaudit scan PATH --format markdown --output ../report.md
repoaudit scan PATH --fail-under 72.5
python -m repoaudit scan PATH
```

Reports go to standard output unless `--output` names a file. The output file must be
outside the scanned directory and its parent must exist; an existing regular file is
replaced atomically where the file system supports it. Reports are UTF-8 with LF line
endings and no byte order mark.

### Example

The examples below come from a synthetic repository named `demo` that has a README with
installation and usage sections, an MIT license, a `pyproject.toml`, one source module and
one test, and no CI configuration. Text output (excerpt):

```text
RepoAudit 0.1.0 - repository hygiene report
Target: demo
Score: 57/100 (inconclusive: 0 points, upper bound 57)
Scan: complete
Report schema: 1.0 | VCS: none

Categories
  Documentation            14/20 (upper bound 14, 4 pass, 3 fail, 0 inconclusive)
  Repository structure     13/15 (upper bound 13, 5 pass, 1 fail, 0 inconclusive)
  Testing                  14/20 (upper bound 14, 3 pass, 2 fail, 0 inconclusive)
  CI/CD                     0/15 (upper bound 0, 0 pass, 5 fail, 0 inconclusive)
  Security hygiene         14/20 (upper bound 14, 3 pass, 2 fail, 0 inconclusive)
  Maintainability           2/10 (upper bound 2, 1 pass, 5 fail, 0 inconclusive)

Rules
  PASS  DOC-001  README file present at root                                  4/4
        A README file is present at the repository root.
        Basis: evidence_found (presence, deterministic)
        Evidence: README.md
  FAIL  DOC-002  README has substantive content                               0/2
        The README contains 165 non-whitespace characters; at least 300 are required.
        Basis: evidence_absent (presence, heuristic), prerequisite DOC-001
```

JSON output (`--format json`, excerpt of the summary):

```json
{
  "summary": {
    "score": 57,
    "max_score": 100,
    "inconclusive_points": 0,
    "score_upper_bound": 57,
    "threshold": null,
    "threshold_met": null,
    "scan_complete": true,
    "rules_total": 34,
    "rules_passed": 16,
    "rules_failed": 18,
    "rules_inconclusive": 0
  }
}
```

The JSON report follows the
[versioned JSON Schema](https://github.com/Monad65537/repoaudit/blob/main/docs/report.schema.json).
Markdown output (`--format markdown`, excerpt):

```markdown
# RepoAudit 0.1.0 - repository hygiene report

| Summary | Value |
| --- | --- |
| Target | demo |
| Scan | complete |
| Score | 57/100 |
| Upper bound | 57 |
```

### Thresholds and Exit Codes

| Exit code | Meaning |
|---|---|
| `0` | The report was delivered and any threshold was met. Also used for `--help` and `--version`. |
| `1` | The report was delivered, but the lower score is below `--fail-under`. |
| `2` | Invalid input or an operational failure, including a report that could not be written. |

```console
$ repoaudit scan demo --fail-under 60 > report.txt
repoaudit: score 57 is below threshold 60
$ echo $?
1
$ repoaudit scan missing-dir
repoaudit: error: path_not_found: 'missing-dir' does not exist
$ echo $?
2
```

Thresholds are decimal values from 0 to 100, and a score equal to the threshold passes.
The threshold is compared with the lower score. A report delivery failure takes
precedence over a threshold failure.

## Audit Categories

| Category | Rules | Maximum points |
|---|---|---|
| Documentation | DOC-001..DOC-007 | 20 |
| Repository structure | STR-001..STR-006 | 15 |
| Testing | TST-001..TST-005 | 20 |
| CI/CD | CI-001..CI-005 | 15 |
| Security hygiene | SEC-001..SEC-005 | 20 |
| Maintainability | MNT-001..MNT-006 | 10 |
| **Total** | 34 rules | **100** |

## Interpreting Results

- The **score** (lower bound) is the sum of the weights of the rules that passed.
- The **upper bound** adds the weights of the inconclusive rules: the score the repository
  could reach if every inconclusive rule passed.
- A rule is **inconclusive** when its evidence could not be inspected, for example a file
  that could not be read, a link that was not followed or a resource limit. It is never
  counted as a pass.
- A scan is **incomplete** when an entry could not be traversed or read for a reason other
  than a documented policy (for example a permission error, an offline file or a limit).
  An incomplete scan still delivers a report, lists its coverage gaps and applies the
  same threshold comparison to the lower score.

A score reflects conformance to RepoAudit's documented catalog only. It is not a measure
of software quality, correctness or security, and a perfect score does not establish any
of them.

## Security and Privacy Limitations

- RepoAudit is a heuristic static auditor. It is not a sandbox, a malware scanner, a
  vulnerability scanner or a comprehensive secret scanner.
- The secret detector covers 13 documented patterns; no finding does not mean no secret.
  RepoAudit inspects the working tree, not Git history.
- Matched secret values are never stored or printed, but file and directory names appear
  in reports (escaped). A secret embedded in a file name would be disclosed.
- On Windows, traversal and reads are path-based. A file swapped for a link at the moment
  it is read cannot be fully excluded; identity checks reduce but do not eliminate this
  race. On Linux and macOS, traversal and reads are descriptor-relative with `O_NOFOLLOW`.
  Auditing a tree that is being modified concurrently by an adversary is outside the
  supported use.
- Some CI rules, including CI-005 (build or release automation), are line-pattern
  heuristics; for example, uploading test results with `actions/upload-artifact` earns
  CI-005 credit.

The complete list is in
[SPECIFICATION.md, Section 12](https://github.com/Monad65537/repoaudit/blob/main/SPECIFICATION.md#12-limitations),
and the security policy is in [SECURITY.md](https://github.com/Monad65537/repoaudit/blob/main/SECURITY.md).

## Platform Verification

The release gates (SPECIFICATION.md, Section 11.4) require the full test suite on three
operating systems and three Python versions, including mandatory real file-system tests
on Linux and macOS. The released commit `36ebfaf` (tag `v0.1.0`) passed all ten jobs of
[workflow run 49022470347](https://github.com/Monad65537/repoaudit/actions/runs/49022470347): one Linux job that built the wheel and sdist once, and
nine verification jobs. Each configuration collected 1,704 tests:

| Runner image | Architecture | Python | Passed | Skipped | Failed |
|---|---|---|---|---|---|
| Ubuntu 26.04 | x86_64 | 3.12, 3.13, 3.14 | 1,686 per job | 18 per job | 0 |
| macOS 26 | arm64 | 3.12, 3.13, 3.14 | 1,684 per job | 20 per job | 0 |
| Windows Server 2025 | x64 | 3.12, 3.13, 3.14 | 1,678 per job | 26 per job | 0 |

Five skips per job are the installed-distribution tests, which run in their own required
step instead and passed on all nine jobs (45 of 45 executions) against the released files.
Every other skip comes from a capability probe (for example, junction tests run only on
Windows and named-pipe tests only on POSIX). All nine mandatory POSIX descriptor-access
tests passed on each of the six Linux and macOS jobs (54 of 54). Later commits are
verified only by their own run of the same workflow. Other operating systems,
architectures, Python implementations and file systems are not verified.

## Development

```sh
uv sync --locked
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv pip check
```

Contributions follow
[CONTRIBUTING.md](https://github.com/Monad65537/repoaudit/blob/main/CONTRIBUTING.md) and
[AGENTS.md](https://github.com/Monad65537/repoaudit/blob/main/AGENTS.md). The product
contract is
[SPECIFICATION.md](https://github.com/Monad65537/repoaudit/blob/main/SPECIFICATION.md); the
release evidence is summarized in
[docs/RELEASE_AUDIT.md](https://github.com/Monad65537/repoaudit/blob/main/docs/RELEASE_AUDIT.md).

## License

RepoAudit is distributed under the MIT License. Copyright (c) 2026 Monad. See
[LICENSE](https://github.com/Monad65537/repoaudit/blob/main/LICENSE).
