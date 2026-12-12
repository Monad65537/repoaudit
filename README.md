# RepoAudit

> **Unreleased development version (0.1.0).** The public CLI is available from this checkout.
> Publication is subject to the project's remaining phase approvals and mandatory release gates.

RepoAudit statically inspects a local repository against 34 documented hygiene rules. It
works offline and treats repository contents as untrusted, read-only input. Reports cover
documentation, repository structure, testing, CI/CD, security hygiene and maintainability.

## Installation

From a checkout of RepoAudit, use Python 3.12 or newer and uv.

```sh
uv sync --locked
uv run repoaudit --version
```

This installs the package in the project-local `.venv` with the development tools
(pytest, Ruff and jsonschema). RepoAudit uses only the standard library at runtime and
declares no runtime dependencies.

## Usage

```sh
uv run repoaudit --help
uv run repoaudit scan .
uv run repoaudit scan . --format json --output ../repoaudit.json
uv run repoaudit scan . --format markdown --output ../repoaudit.md
uv run repoaudit scan . --fail-under 72.5
```

Text is the default. JSON is suitable for automation, and Markdown is suitable for
review or sharing. Reports go to stdout unless `--output` supplies a file. The resolved
file must be outside the scanned directory and have an existing parent. A regular file
at that destination is replaced atomically on a filesystem that supports replacement.

| Exit code | Meaning |
|---|---|
| `0` | The report was delivered and any threshold was met. Also used for help and version. |
| `1` | The report was delivered, but the lower score was below `--fail-under`. |
| `2` | Invalid input or operational failure, including a report-write failure. |

A valid incomplete scan still delivers a report, lists its coverage gaps and applies
the same threshold comparison as a complete scan. Thresholds take decimal values from
0 to 100, and equality passes. A report delivery failure takes precedence over a
threshold failure.

## Interpreting results

The score sums the weights of rules that passed. The upper bound adds the weight of
inconclusive rules. Both describe conformance to the documented catalog. A perfect
score does not establish software quality, correctness or security.

RepoAudit uses size and count limits, skips documented directories and link targets,
and uses heuristics for CI, test conventions and the 13 potential-secret patterns.
Secret findings carry a pattern ID and location. Escaped filenames remain visible and
can themselves disclose sensitive text. The specification documents filesystem races,
the external-output safety model and mandatory release gates.
[Specification and limitations](SPECIFICATION.md#12-limitations)

## Development Setup

```sh
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv pip check
```

## Platform Status

Development and local verification use Windows. A CI workflow
(`.github/workflows/ci.yml`) is prepared for Linux, Windows and macOS with Python 3.12,
3.13 and 3.14, and requires the real POSIX file-system tests to pass on Linux and macOS.
It has not yet run, so Linux and macOS support is not verified.

## Documentation

- [SPECIFICATION.md](SPECIFICATION.md): product specification, rule catalog and report
  formats.
- [JSON report schema](docs/report.schema.json)
- [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md): delivery phases and test
  catalog.
- [docs/REQUIREMENTS_TRACEABILITY.md](docs/REQUIREMENTS_TRACEABILITY.md): mapping from
  requirements to tests.
- [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md): contribution guidelines.
- [SECURITY.md](SECURITY.md): security policy.

## License

RepoAudit is distributed under the MIT License. See [LICENSE](LICENSE).
