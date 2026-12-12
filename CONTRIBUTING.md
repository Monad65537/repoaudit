# Contributing to RepoAudit

Thank you for your interest in RepoAudit. The project is being built and released in
reviewed phases (see [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md)).
The normative rules for all contributors, human or automated, are in
[AGENTS.md](AGENTS.md); this document summarizes the practical workflow.

## Development Environment

Requirements: Python 3.12 or newer and [uv](https://docs.astral.sh/uv/).

```
uv sync --locked
```

This creates a project-local virtual environment in `.venv/` and installs RepoAudit in
editable mode with the development tools pinned in `uv.lock`. Do not install project
dependencies globally.

## Checks

Run all checks before proposing a change:

```
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv pip check
```

To verify the release distributions as well, build them outside the checkout and run the
packaging tests against them (they skip without `REPOAUDIT_DIST_DIR`):

```
uv build --build-constraints .github/build-constraints.txt --require-hashes --out-dir ../dist
REPOAUDIT_DIST_DIR=../dist uv run pytest tests/packaging
```

## Guidelines

- RepoAudit has no third-party runtime dependencies. Runtime code uses the Python standard
  library only.
- RepoAudit must never execute, modify or follow links out of the inspected repository, and
  must never access the network. Changes that touch file-system access are reviewed against
  `SPECIFICATION.md` Sections 5 and 11.
- Output must be deterministic. Sort explicitly; do not depend on file-system order, hash
  order, time, locale or environment.
- Rule identifiers are permanent and rule weights are fixed. A change to a rule must update
  the specification, the catalog, the traceability matrix and the tests together (see the
  change-control section of [AGENTS.md](AGENTS.md)).
- Link each test to its test-catalog ID in `docs/IMPLEMENTATION_PLAN.md` with
  `@pytest.mark.trace("T-...")`; the traceability test checks these links.
- Tests must use independent, literal expected values. Never commit literal strings that
  match the secret patterns of `SPECIFICATION.md` Section 10; construct test secrets at run
  time from fragments.
- Text files use UTF-8 and LF line endings (enforced by `.gitattributes` and
  `.editorconfig`).
- Commit messages must not contain AI co-author or AI attribution trailers.
