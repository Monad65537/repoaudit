# AGENTS.md

Guidance for automated agents and human contributors working on RepoAudit. This file is
normative for how work is done; `SPECIFICATION.md` is normative for what the product does.
When they appear to conflict, stop and ask the maintainer.

## Project Summary

RepoAudit is a deterministic, offline Python CLI that statically audits repository hygiene
against a fixed rule catalog (34 rules, 100 points) and produces text, JSON or Markdown
reports. See `SPECIFICATION.md` for the contract and `docs/IMPLEMENTATION_PLAN.md` for the
phased delivery plan.

## Phase Gating

- Work proceeds in the phases defined in `docs/IMPLEMENTATION_PLAN.md`.
- Do not start a phase without explicit approval from the maintainer. At the end of each
  phase, report results and stop.
- Do not implement features from later phases early, even if convenient.

## Version Control Policy

- Do not create commits, tags, releases, branches on remotes or remote repositories, and do
  not push, unless the maintainer explicitly asks for that specific action.
- Never add AI co-author or AI attribution trailers (for example `Co-Authored-By:` lines
  naming an AI model) to commits, tags or pull requests.
- Never commit secrets, credentials, `.env` files or files containing literal strings that
  match RepoAudit's secret patterns.

## Environment and Commands

- Python 3.12 or newer. Development uses `uv` with the committed `uv.lock`; `.python-version`
  pins the minor version. The virtual environment is project-local (`.venv/`); never install
  project dependencies globally.
- Setup: `uv sync --locked` (installs the package in editable mode with the `dev` group).
- Tests: `uv run pytest -q`
- Lint: `uv run ruff check .`
- Format check: `uv run ruff format --check .`
- Without uv: `python -m venv .venv`, activate it, `python -m pip install -e . pytest ruff jsonschema`.
- Dependency consistency: `uv pip check`
- Release build (outside the repository or in the ignored `dist/`):
  `uv build --build-constraints .github/build-constraints.txt --require-hashes --out-dir DIR`;
  then `REPOAUDIT_DIST_DIR=DIR uv run pytest tests/packaging` (T-PKG-001, T-PKG-002). Without
  `REPOAUDIT_DIST_DIR` those tests skip. Build release artifacts on Linux (Spec 11.5).
- All checks (tests, lint, format, dependency check) must pass before a phase is reported
  complete. Report only results of commands that were actually run.

## Non-Negotiable Invariants

1. **Standard library only at runtime.** `[project].dependencies` stays empty. pytest,
   Ruff and jsonschema (schema validation in tests only) are the only development tools;
   adding any other dependency requires approval.
2. **Never execute or modify the scanned repository.** No `subprocess`, `os.system`,
   `os.exec*`, `os.spawn*`, `os.startfile`, `eval`, `exec`, dynamic import of scanned paths,
   `pickle`, `marshal`, `shelve` or `ctypes` in `src/`. No file is opened for writing inside
   the scanned root. RepoAudit never invokes Git.
3. **No network access.** No `socket`, `ssl`, `urllib.request`, `http.client`, `ftplib` or
   `smtplib` in `src/`. Never open Windows offline/cloud-placeholder files.
4. **Never follow links.** Check `is_symlink()`/`is_junction()`/reparse-point attributes
   before `is_dir()`; on Windows, `is_dir(follow_symlinks=False)` is `True` for junctions.
5. **Bounded everything.** All traversal and reads respect `ScanLimits`. New regular
   expressions use bounded quantifiers and no nested quantifiers.
6. **Determinism.** Sort explicitly with the `RelPath` sort key; never rely on set or dict
   iteration order, file-system order, `hash()`, time, locale or environment. Reports contain
   no timestamps, absolute paths, host or user names.
7. **Evidence honesty.** Use the three statuses exactly as defined in `SPECIFICATION.md`
   Section 6. Missing evidence yields `inconclusive`, never `pass` or a silent `fail`. No
   vacuous credit for empty subject sets.
8. **Secret redaction.** Secret matches record only pattern ID and line number. Never store,
   log, print, hash or measure matched values.
9. **No silent errors.** Every `OSError`, decode error and parse error that affects coverage
   is recorded as a skip or diagnostic. Bare `except:` and `except Exception: pass` are
   forbidden. Unexpected exceptions abort with exit code 2.
10. **Untrusted names.** Every repository-derived string is converted to a display path and
    escaped for the output format before rendering.

## Rule Catalog Change Control

- Rule IDs are permanent. Never renumber, reuse or repurpose an ID.
- Category maxima are fixed (20/15/20/15/20/10) and the total is exactly 100.
- Any change to a rule's weight, archetype, pass condition or recognized names must update,
  in the same change: `SPECIFICATION.md` (Sections 7.2-7.4 and appendices), the catalog in
  `src/repoaudit/rules/`, `docs/REQUIREMENTS_TRACEABILITY.md`, the rule tests, and the
  manually calculated acceptance-fixture scores.
- The rule table in `SPECIFICATION.md` between the `rule-table` markers is parsed by tests;
  keep its format intact.
- `docs/RULES.md` is generated from the catalog: after an approved catalog change, run
  `uv run python tests/helpers/rules_doc.py` (T-DOC-003 fails until it matches).

## Coding Standards

- Ruff with the configuration in `pyproject.toml` (line length 100, target `py312`).
- Type hints on all public functions; `from __future__ import annotations` is not needed on
  3.12+.
- Frozen, slotted dataclasses and `StrEnum` for models; tuples for collections in models.
- Rules are pure functions of `AuditContext`; they never touch the file system.
- Use `pathlib`/`os` filesystem access only in `paths.py`, `scanner.py`, `reader.py` and
  `report_output.py`. Only `reader.py` opens scanned input files; `scanner.py` opens only
  directory descriptors (`O_DIRECTORY`, descriptor-relative mode). `report_output.py` can
  open a validated external output directory and exclusively create an external staging
  file for `--output`. Verify these boundaries with T-SAF-005 and T-CLI-015.
- Public text (messages, recommendations, documentation) is professional English and
  uses ASCII in fixed templates.

## Testing Standards

- Every rule has tests for `pass`, `fail` and (where reachable) `inconclusive`, plus
  prerequisite and no-subject behavior where applicable.
- Test repositories are synthesized in `tmp_path` by builder helpers; do not commit fixture
  trees that contain sensitive file names or secret-like strings.
- Synthetic secrets are assembled at run time from fragments (for example
  `"AKIA" + "Q" * 16`), so the repository itself never contains a matching literal.
- Acceptance fixtures use literal, manually calculated expected scores with a per-rule
  justification table in the test module. Never compute expected scores from the catalog.
- Tests that need symbolic-link privileges must detect lack of privilege and `pytest.skip`
  with a clear reason; never weaken production code to make a test pass.
- Platform-dependent tests skip only through the capability probes in
  `tests/helpers/fs_caps.py`, never by operating-system name. Races and unavailable
  capabilities are simulated with the narrowly scoped helpers in
  `tests/helpers/fault_injection.py`; test docstrings say whether a test is real or
  simulated.
- Golden report files are compared byte-for-byte and must be stored with LF line endings
  (enforced by `.gitattributes`).
- Tests must not access the network or depend on the machine's locale or time zone.
- CI (`.github/workflows/ci.yml`) keeps `permissions: contents: read`, pins every action to
  a verified full commit SHA with its release in a comment, and puts no `${{ }}` expression
  inside a `run` script. Every test in `tests/acceptance/test_posix_access.py` must be
  listed in `REQUIRED_POSIX_TESTS` of `.github/scripts/ci_evidence.py`; T-XPL-004 checks
  this. Do not mark RG-1 or RG-2 verified without a successful run of all nine jobs.

## Documentation

- Keep `SPECIFICATION.md`, `docs/IMPLEMENTATION_PLAN.md` and
  `docs/REQUIREMENTS_TRACEABILITY.md` consistent with the code at the end of every phase.
- Record new assumptions or decisions in the specification rather than only in code
  comments.
