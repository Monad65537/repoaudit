# RepoAudit Requirements Traceability Matrix

| Field | Value |
|---|---|
| Version | 0.1.0 |
| Baseline | `SPECIFICATION.md` (change record through Phase 5C, Appendix D.7) |
| Test catalog | `docs/IMPLEMENTATION_PLAN.md`, Section 8 |

This matrix maps every product requirement from the project brief to the specification
section that refines it, the design element that implements it and the planned tests that
verify it. Every requirement maps to at least one planned test, every test ID below exists
in the test catalog, and every catalog test is referenced by at least one row. These
properties are enforced by test T-DOC-001.

Source codes: **B-TECH** technical requirements, **B-FUNC** functional requirements,
**B-CLI** CLI requirements, **B-SEC** security and correctness requirements, **B-TEST**
testing requirements, **B-OBJ** project objective, **B-P1** Phase 1 brief, **B-P2** Phase 2
brief, **B-P3** Phase 3 brief, **B-P4** Phase 4 brief.

## 1. Product Requirements

<!-- req-table:begin -->
| Req ID | Requirement | Source | Specification | Design element | Tests |
|---|---|---|---|---|---|
| REQ-T01 | Python 3.12 or newer | B-TECH | 2 (TC-1) | `pyproject.toml` | T-QA-002, T-PKG-001, T-XPL-001 |
| REQ-T02 | Standard library only at runtime | B-TECH | 2 (TC-2), 11.1 | `pyproject.toml`, AGENTS.md invariant 1 | T-QA-002, T-PKG-001, T-SAF-004 |
| REQ-T03 | pytest for testing | B-TECH | 2 (TC-3) | `[dependency-groups] dev`, `tests/` | T-XPL-001, T-QA-001 |
| REQ-T04 | Ruff for linting and formatting | B-TECH | 2 (TC-3) | `[tool.ruff]` | T-QA-001 |
| REQ-T05 | Standard pyproject.toml packaging with src layout | B-TECH | 2 (TC-4, TC-8), 4.2 | `pyproject.toml`, `src/repoaudit/` | T-PKG-001, T-PKG-002 |
| REQ-T06 | MIT license | B-TECH | 2 (TC-5) | `LICENSE`, `license = "MIT"` | T-PKG-001 |
| REQ-T07 | Cross-platform: Windows, Linux, macOS | B-TECH | 2 (TC-6), 11.3 | `paths.py`, `scanner.py`, `.github/workflows/ci.yml` | T-XPL-001, T-XPL-002, T-XPL-003, T-XPL-004, T-XPL-005, T-LNK-003, T-PTH-002, T-PTH-004 |
| REQ-T08 | Version 0.1.0 | B-TECH | 2 (TC-7) | `repoaudit.__version__` | T-QA-003, T-CLI-001, T-PKG-001, T-ERR-001 |
| REQ-F01 | Six categories with fixed maximum weights 20/15/20/15/20/10 | B-FUNC | 7.1, 7.3 | `rules/catalog.py` | T-CAT-002, T-CAT-004, T-DOC-002 |
| REQ-F02 | Total maximum score exactly 100 | B-FUNC | 6.1, 7.3 | `rules/catalog.py`, `scoring.py` | T-CAT-002, T-SCO-003, T-ACC-003 |
| REQ-F03 | Explicit deterministic rules with stable IDs, weights, observable evidence and actionable recommendations | B-FUNC | 7.2, 7.4, Appendix A-C | `rules/*`, `RuleSpec` | T-CAT-001, T-CAT-003, T-CAT-004, T-CAT-005, T-CAT-006, T-CAT-007, T-RUL-DOC-001, T-RPT-007, T-CAT-008 |
| REQ-F04 | Score derived exclusively from documented rules | B-FUNC | 6.4 | `scoring.py` | T-SCO-001, T-SCO-002, T-SCO-003, T-SCO-004, T-CAT-006, T-ACC-001, T-ACC-002, T-ACC-003, T-ACC-004 |
| REQ-F05 | Score never presented as proof of quality or security | B-FUNC | 1.3, 9.6 | renderers (disclaimer) | T-RPT-007, T-RPT-010 |
| REQ-F06 | Missing evidence not confused with evidence of absence | B-FUNC | 6.1, 6.2 | `engine.py`, rule archetypes | T-ENG-001, T-ENG-005, T-LNK-008, T-RUL-SEC-002, T-RUL-MNT-005, T-ACC-005, T-MOD-002 |
| REQ-F07 | Limitations documented and reported | B-FUNC | 9.6, 12 | renderers (limitations) | T-RPT-007 |
| REQ-F08 | Explicit handling of incomplete scans | B-FUNC | 5.10, 6.4, 6.5, 8.4 | `Inventory`, `scoring.py`, `cli.py` | T-SCN-005, T-SCN-006, T-ACC-005, T-ACC-007, T-CLI-011, T-MOD-002, T-SCN-007, T-SCN-014, T-SCN-015, T-MOD-003 |
| REQ-C01 | `repoaudit scan PATH` (text by default) | B-CLI | 8.1 | `cli.py` | T-CLI-003 |
| REQ-C02 | `--format text` | B-CLI | 8.1, 9.3 | `text_report.py` | T-CLI-003, T-RPT-003 |
| REQ-C03 | `--format json` | B-CLI | 8.1, 9.2 | `json_report.py`, `docs/report.schema.json` | T-CLI-003, T-RPT-001, T-RPT-002, T-RPT-011 |
| REQ-C04 | `--format markdown` | B-CLI | 8.1, 9.4 | `markdown_report.py` | T-CLI-003, T-RPT-004 |
| REQ-C05 | `--output FILE` | B-CLI | 8.3 | `paths.py`, `report_output.py` | T-CLI-004, T-CLI-005, T-CLI-006, T-CLI-014, T-CLI-015 |
| REQ-C06 | `--fail-under SCORE` | B-CLI | 6.5, 8.1 | `cli.py` | T-CLI-009, T-CLI-010, T-CLI-011, T-THR-001 |
| REQ-C07 | `repoaudit --version` | B-CLI | 8.1 | `cli.py` | T-CLI-001, T-PKG-002 |
| REQ-C08 | `repoaudit --help` | B-CLI | 8.1 | `cli.py` | T-CLI-002 |
| REQ-C09 | Exit 0: audit completed and threshold satisfied if given | B-CLI | 8.2 | `cli.py` | T-CLI-003, T-CLI-010 |
| REQ-C10 | Exit 1: audit completed and score below threshold | B-CLI | 8.2 | `cli.py` | T-CLI-010, T-CLI-013 |
| REQ-C11 | Exit 2: invalid input or operational failure | B-CLI | 8.2 | `cli.py`, `errors.py` | T-CLI-005, T-CLI-006, T-CLI-007, T-CLI-008, T-CLI-009, T-CLI-012, T-ENG-003, T-SCN-009, T-ERR-001, T-CLI-015 |
| REQ-C12 | Reports include total score, category scores, rule results, findings, recommendations, scan completeness and limitations | B-CLI | 9.1-9.4 | `serialize.py`, renderers | T-RPT-001, T-RPT-007 |
| REQ-S01 | Treat all scanned content as untrusted | B-SEC | 5.8, 9.4, 11.1 (S6) | `sanitize.py`, `paths.py`, `manifests.py` | T-RPT-006, T-PTH-003, T-RD-008 |
| REQ-S02 | Never execute repository code, scripts, hooks, workflows or commands | B-SEC | 11.1 (S1) | no execution APIs in `src/` | T-SAF-003, T-SAF-004 |
| REQ-S03 | Never follow symbolic links or junctions | B-SEC | 5.2, 5.4 | `scanner.py`, `reader.py` | T-LNK-001, T-LNK-002, T-LNK-003, T-LNK-004, T-LNK-005, T-LNK-006, T-LNK-007, T-RD-015, T-SAF-006, T-RG-001, T-RG-002 |
| REQ-S04 | Documented exclusion of Git internals, virtual environments, dependency directories, caches and generated artifacts | B-SEC | 5.3 | `exclusions.py` | T-SCN-002, T-SCN-003, T-SCN-004 |
| REQ-S05 | Bounded traversal and bounded file reading | B-SEC | 5.5, 5.7 | `limits.py`, `scanner.py`, `analysis.py` | T-SCN-005, T-SCN-006, T-SCN-007, T-RD-001, T-RD-002, T-RD-007, T-ENG-004, T-SEC-005, T-ACC-007, T-LIM-001, T-SCN-016, T-RD-011, T-RD-016 |
| REQ-S06 | Explicit handling of permission errors, malformed files, binary files and unsupported encodings | B-SEC | 5.4, 5.6, 5.8, 5.10 | `reader.py`, `manifests.py` | T-SCN-008, T-SCN-010, T-RD-003, T-RD-004, T-RD-005, T-RD-006, T-RD-008, T-RD-010, T-SCN-011, T-SCN-013, T-RD-011 |
| REQ-S07 | Detect selected secret patterns without exposing values | B-SEC | 10 | `secrets.py` | T-SEC-001, T-SEC-002, T-SEC-003, T-SEC-004, T-SEC-006, T-RUL-SEC-002, T-ACC-006, T-SAF-008 |
| REQ-S08 | Distinguish heuristic findings from verified vulnerabilities | B-SEC | 4.3 (Confidence), 9.6 | `Finding.confidence`, renderers | T-RPT-010, T-CAT-007 |
| REQ-S09 | No claim of comprehensive vulnerability detection | B-SEC | 1.2, 9.6, 12 | disclaimer and limitations | T-RPT-007, T-RPT-010 |
| REQ-S10 | Deterministic traversal, evaluation, finding ordering and serialization | B-SEC | 5.2, 5.5, 6.3, 9.5, 11.2 | `paths.py`, `engine.py`, `serialize.py` | T-SCN-001, T-ENG-002, T-RPT-008, T-DET-001, T-DET-002, T-DET-003, T-DET-004, T-CAT-008, T-SCN-007, T-SAF-007 |
| REQ-S11 | No absolute machine-specific paths in reports | B-SEC | 5.1, 5.9, 9.1 | `paths.py`, `audit.py`, `serialize.py` | T-PTH-001, T-RPT-005, T-SAF-008 |
| REQ-S12 | Never silently ignore errors affecting completeness | B-SEC | 5.10, 8.4, 11.1 (S8) | `Inventory.skips`, diagnostics, stderr warning | T-SCN-008, T-SCN-012, T-RD-006, T-CLI-011, T-ACC-005, T-SCN-013, T-SCN-014, T-SCN-015, T-RD-012 |
| REQ-S13 | Never intentionally modify scanned repositories | B-SEC | 5.4, 8.3, 11.1 (S3), 12 (L17) | read-only open flags, output-path guard and atomic replacement | T-SAF-001, T-CLI-005, T-SAF-005, T-SAF-007, T-CLI-015 |
| REQ-S14 | Offline operation without network access or credentials | B-OBJ | 1, 5.2, 11.1 (S2) | no network APIs; offline-file guard | T-SAF-002, T-SAF-004, T-SCN-011 |
| REQ-Q01 | Tests for individual audit rules | B-TEST | 7.4 | `tests/rules/` | T-RUL-DOC-001, T-RUL-STR-001, T-RUL-TST-001, T-RUL-CI-001, T-RUL-SEC-001, T-RUL-MNT-001 |
| REQ-Q02 | Tests for exact scoring and category weight invariants | B-TEST | 6.4, 7.3 | `tests/unit/test_catalog.py`, `test_scoring.py` | T-CAT-002, T-CAT-004, T-SCO-001, T-SCO-002, T-SCO-003, T-MOD-002 |
| REQ-Q03 | Tests for deterministic output | B-TEST | 11.2 | `tests/acceptance/test_determinism.py` | T-DET-001, T-DET-002, T-DET-003, T-DET-004 |
| REQ-Q04 | Tests with complete and minimal synthetic repositories | B-TEST | Plan 9 | `tests/helpers/repo_builder.py` | T-ACC-001, T-ACC-002, T-ACC-003, T-ACC-004 |
| REQ-Q05 | Tests for missing, empty, malformed and inaccessible files | B-TEST | 5.4, 5.6, 5.8 | `tests/unit/`, `tests/rules/` | T-RD-005, T-RD-006, T-RD-008, T-RD-010, T-SCN-008, T-SCN-014, T-LNK-006 |
| REQ-Q06 | Tests for directory exclusions | B-TEST | 5.3 | `tests/unit/test_exclusions.py` | T-SCN-002, T-SCN-003, T-SCN-004 |
| REQ-Q07 | Tests for symlink and junction safety | B-TEST | 5.2, 5.4 | `tests/unit/test_links.py` | T-LNK-001, T-LNK-002, T-LNK-003, T-LNK-004, T-LNK-005, T-LNK-006, T-LNK-007, T-SAF-006 |
| REQ-Q08 | Tests for resource limits | B-TEST | 5.7 | `tests/unit/test_scanner.py`, `test_analysis.py` | T-SCN-005, T-SCN-006, T-SCN-007, T-RD-001, T-RD-002, T-ACC-007, T-SCN-016, T-RD-016 |
| REQ-Q09 | Tests for secret redaction | B-TEST | 10 | `tests/acceptance/test_safety.py`, `tests/unit/test_secrets.py` | T-SEC-003, T-SEC-006, T-SEC-007, T-SAF-008 |
| REQ-Q10 | Tests for report serialization | B-TEST | 9 | `tests/reporting/` | T-RPT-001, T-RPT-002, T-RPT-003, T-RPT-004, T-RPT-009, T-RPT-011 |
| REQ-Q11 | Tests for CLI behavior and exit codes | B-TEST | 8 | `tests/cli/` | T-CLI-001, T-CLI-002, T-CLI-003, T-CLI-007, T-CLI-008, T-CLI-012, T-CLI-013, T-CLI-014, T-ERR-001 |
| REQ-Q12 | Tests for threshold boundary conditions | B-TEST | 6.5 | `tests/cli/test_exit_codes.py` | T-CLI-009, T-CLI-010, T-CLI-011, T-THR-001 |
| REQ-Q13 | Tests for cross-platform behavior | B-TEST | 11.3 | `.github/workflows/ci.yml`, `tests/acceptance/test_portability.py` | T-XPL-001, T-XPL-002, T-XPL-003, T-XPL-004, T-XPL-005, T-RD-009, T-LNK-003 |
| REQ-Q14 | Package installation and CLI smoke tests | B-TEST | 2 (TC-4, TC-8), 11.5 | `tests/packaging/`, `.github/build-constraints.txt`, build job of `.github/workflows/ci.yml` (Phase 5C) | T-PKG-001, T-PKG-002, T-XPL-004 |
| REQ-Q15 | Independent, manually calculated expected scores for acceptance fixtures | B-TEST | Plan 9 | `tests/acceptance/test_fixtures.py` | T-ACC-001, T-ACC-002, T-ACC-003, T-ACC-004, T-ACC-005 |
| REQ-D01 | Immutable domain models; invalid states impossible or rejected at construction | B-P1 | 4.3, 6.2 | `models.py`, `limits.py`, `paths.py` | T-MOD-001, T-MOD-002, T-LIM-001, T-PTH-001, T-MOD-003 |
| REQ-D02 | Stable operational error codes | B-P1 | 8.4 | `errors.py` | T-ERR-001, T-CLI-007, T-CLI-009 |
| REQ-D03 | Rule metadata defines ID, category, title, weight, description, evidence requirements, recommendation and prerequisite | B-P1 | 4.3, 7.2, 7.4 | `rules/catalog.py` | T-CAT-007, T-CAT-006, T-DOC-002 |
| REQ-D04 | History of the development stub and its replacement by real scan execution in Phase 4 | B-P1, B-P4 | 8.6, Appendix D.4 | `cli.py` | T-CLI-014 |
| REQ-D05 | Specification, plan and traceability remain mutually consistent | B-P1 | Appendix D | documents, `docs/RULES.md` | T-DOC-001, T-DOC-002, T-DOC-003, T-CAT-006 |
| REQ-P01 | Scanner limits constrain the work performed, not only retained entries; huge directories are handled by a documented deterministic all-or-nothing strategy | B-P2 | 5.7 | `scanner.py` (`_list`) | T-SCN-006, T-SCN-007, T-SCN-016 |
| REQ-P02 | Entries are classified from `lstat`; links, junctions and reparse points are checked before directory and file types; offline and unsupported reparse entries are gaps | B-P2 | 5.2 | `scanner.py` (`classify`) | T-LNK-003, T-LNK-005, T-SCN-010, T-SCN-011 |
| REQ-P03 | The reader revalidates ancestors and the file before opening, checks the descriptor identity, reads in bounded chunks and detects changes during the read | B-P2 | 5.4 | `reader.py` | T-LNK-006, T-RD-012, T-RD-015 |
| REQ-P04 | Each file is read at most once, only by the reader; the scanner opens no files | B-P2 | 5.4, 5.5 | `reader.py`, `scanner.py` | T-RD-014, T-SAF-005 |
| REQ-P05 | Retained content never leaks through repr, exceptions, logs or generic serialization, and its size is bounded by the read budget | B-P2 | 4.3, 5.5, 11.1 (S7) | `models.Content` | T-RD-013, T-SEC-003 |
| REQ-P06 | A failed read or incomplete traversal is never represented as an empty successful result; residual race limitations are documented rather than claimed away | B-P2 | 5.10, 12 (L10) | `Inventory`, `FileRead` | T-MOD-003, T-SCN-014, T-SCN-015, T-RD-012 |
| REQ-E01 | Priority analysis uses one reader and one budget, retains workload-specific content and resolves root-only CI evidence | B-P3 | 4, 5.5, 7.6, Appendix A.9 | `analysis.py`, `context.py`, `facts/names.py` | T-RD-007, T-SAF-005, T-RUL-CI-001, T-RUL-TST-004, T-RUL-TST-005 |
| REQ-E02 | Rules decide on the documented evidence level, scope and prerequisite. Configuration facts distinguish presence from interpretation | B-P3 | 5.8, 6.2, 6.3, 6.7, 7.4 | `facts/coverage.py`, `facts/manifests.py`, `context.py`, `rules/*` | T-RD-008, T-ENG-001, T-ENG-005, T-RUL-TST-003, T-RUL-TST-005, T-RUL-STR-005, T-RUL-STR-006 |
| REQ-E03 | Reject invalid evaluator registrations or results and report canonical rule order and conservative score bounds | B-P3 | 6.3-6.6 | `engine.py`, `scoring.py`, `audit.py` | T-ENG-001, T-ENG-002, T-ENG-003, T-SCO-002, T-SCO-003, T-ACC-005 |
| REQ-E04 | Freeze active finding codes and enforce stable metadata and exact truncation counts | B-P3 | 5.7, 9.5, 10, Appendix C | `rules/finding_codes.py`, `rules/base.py`, `secrets.py` | T-CAT-009, T-ENG-004, T-SEC-006 |
| REQ-E05 | Audit outcomes contain report-facing metadata without content or absolute roots. Filenames remain visible in escaped form | B-P3 | 4.3, 5.9, 10, 12 (L16) | `audit.py`, `paths.py`, `facts/manifests.py` | T-PTH-003, T-SEC-006, T-SAF-008, T-RPT-005, T-RPT-006 |
| REQ-E06 | POSIX descriptor-relative traversal and read protections and a verified three-platform matrix are mandatory before release. Windows race limitations remain documented | B-P3 | 11.4, 12 (L9, L14) | `scanner.py`, `reader.py` (Phase 5A); `.github/workflows/ci.yml`, `.github/scripts/ci_evidence.py` (Phase 5B.1); verified by run 48995572010 on commit `f422ae8` (Phase 5B.2) | T-XPL-001, T-XPL-004, T-XPL-005, T-RG-001, T-RG-002 |
| REQ-R01 | Validate once before audit dispatch and render one requested format through an allowlisted public model | B-P4 | 4, 8.1, 9.1-9.2 | `cli.py`, `reporting/serialize.py` | T-CLI-003, T-CLI-014, T-RPT-001, T-SAF-008 |
| REQ-R02 | Preserve threshold and operational error precedence after delivering complete or incomplete reports | B-P4 | 6.4-6.5, 8.2-8.4 | `cli.py`, `threshold.py`, `report_output.py` | T-CLI-010, T-CLI-011, T-CLI-012, T-CLI-013, T-CLI-015 |
| REQ-R03 | Compare all 15 fixture-format outputs both byte-for-byte and against independent rule and score expectations | B-P4 | 9, Plan 9 | `tests/reporting/test_golden.py`, `.gitattributes` | T-RPT-002, T-RPT-003, T-RPT-004, T-DET-001 |
| REQ-R04 | External output revalidates the destination and exclusively stages complete bytes before atomic publication | B-P4 | 8.3, 12 (L17) | `paths.py`, `report_output.py` | T-CLI-004, T-CLI-005, T-CLI-006, T-CLI-015, T-SAF-005 |
| REQ-R05 | Public output uses UTF-8/LF and preserves escaped evidence while keeping syntax, operational and privacy diagnostics separate | B-P4 | 5.9, 8.3-8.4, 9.4, 12 (L16) | `cli.py`, `reporting/sanitize.py`, renderers | T-RPT-005, T-RPT-006, T-RPT-009, T-SEC-003, T-CLI-012 |
<!-- req-table:end -->

## 2. Rule Traceability

Every rule in the catalog (`SPECIFICATION.md` Section 7.2) is verified by a dedicated rule
test and by at least one acceptance fixture. Fixture columns show the expected status
(P = pass, F = fail, I = inconclusive) from the manual calculations in
`docs/IMPLEMENTATION_PLAN.md` Section 9.

<!-- rule-trace:begin -->
| Rule ID | Weight | Rule test | AF-EMPTY | AF-MINIMAL | AF-COMPLETE | AF-MIXED | AF-INCOMPLETE |
|---|---|---|---|---|---|---|---|
| DOC-001 | 4 | T-RUL-DOC-001 | F | P | P | P | P |
| DOC-002 | 2 | T-RUL-DOC-002 | F | F | P | P | P |
| DOC-003 | 3 | T-RUL-DOC-003 | F | F | P | P | P |
| DOC-004 | 3 | T-RUL-DOC-004 | F | F | P | F | P |
| DOC-005 | 4 | T-RUL-DOC-005 | F | F | P | F | P |
| DOC-006 | 2 | T-RUL-DOC-006 | F | F | P | P | P |
| DOC-007 | 2 | T-RUL-DOC-007 | F | F | P | F | P |
| STR-001 | 3 | T-RUL-STR-001 | F | F | P | P | P |
| STR-002 | 4 | T-RUL-STR-002 | F | F | P | P | P |
| STR-003 | 2 | T-RUL-STR-003 | F | F | P | F | P |
| STR-004 | 2 | T-RUL-STR-004 | F | P | P | P | P |
| STR-005 | 2 | T-RUL-STR-005 | F | P | P | P | P |
| STR-006 | 2 | T-RUL-STR-006 | F | P | P | P | P |
| TST-001 | 6 | T-RUL-TST-001 | F | F | P | P | P |
| TST-002 | 4 | T-RUL-TST-002 | F | F | P | F | P |
| TST-003 | 4 | T-RUL-TST-003 | F | F | P | F | P |
| TST-004 | 4 | T-RUL-TST-004 | F | F | P | P | P |
| TST-005 | 2 | T-RUL-TST-005 | F | F | P | F | P |
| CI-001 | 5 | T-RUL-CI-001 | F | F | P | P | P |
| CI-002 | 3 | T-RUL-CI-002 | F | F | P | P | P |
| CI-003 | 3 | T-RUL-CI-003 | F | F | P | F | P |
| CI-004 | 2 | T-RUL-CI-004 | F | F | P | F | P |
| CI-005 | 2 | T-RUL-CI-005 | F | F | P | F | P |
| SEC-001 | 4 | T-RUL-SEC-001 | F | F | P | F | P |
| SEC-002 | 8 | T-RUL-SEC-002 | F | P | P | F | I |
| SEC-003 | 4 | T-RUL-SEC-003 | F | P | P | F | P |
| SEC-004 | 2 | T-RUL-SEC-004 | F | F | P | F | P |
| SEC-005 | 2 | T-RUL-SEC-005 | F | F | P | F | P |
| MNT-001 | 3 | T-RUL-MNT-001 | F | F | P | P | P |
| MNT-002 | 1 | T-RUL-MNT-002 | F | F | P | F | P |
| MNT-003 | 1 | T-RUL-MNT-003 | F | F | P | F | P |
| MNT-004 | 2 | T-RUL-MNT-004 | F | F | P | F | P |
| MNT-005 | 2 | T-RUL-MNT-005 | F | F | P | F | I |
| MNT-006 | 1 | T-RUL-MNT-006 | F | F | P | F | P |
<!-- rule-trace:end -->

Expected totals (sum of weights of `P` cells): AF-EMPTY 0, AF-MINIMAL 22, AF-COMPLETE 100,
AF-MIXED 45, AF-INCOMPLETE 90 (inconclusive 10).

## 3. Process Constraints (Verified by Review)

These constraints govern how the project is built rather than what the product does. They
are verified by review at each phase gate, not by automated tests.

| ID | Constraint | Verification |
|---|---|---|
| PROC-01 | Work proceeds phase by phase with explicit approval between phases | Phase reports |
| PROC-02 | No commits, tags, releases, remote repositories or pushes without explicit approval | `git status` and `git log` at each phase gate |
| PROC-03 | No AI co-author attribution | Review of any commit the maintainer requests |
| PROC-04 | Professional English documentation | Review |
| PROC-05 | Specification, plan and traceability kept consistent with code | T-CAT-006, T-DOC-001, T-DOC-002, T-DOC-003 and review at each phase gate |
