# Security Policy

## Project Status

RepoAudit 0.1.0 is an alpha release, published on 2026-12-12 as a GitHub pre-release.
Alpha releases may change the rule catalog, report formats and command-line interface.
Security support is provided on a best-effort basis by a single maintainer, without a
guaranteed response time.

## Supported Versions

| Version | Supported |
|---|---|
| 0.1.0 (alpha, latest release) | Yes, best effort |

Only the latest release receives security fixes. Fixes are published as a new release;
earlier releases are not patched.

## Reporting a Vulnerability

Report vulnerabilities privately through GitHub private vulnerability reporting:
[https://github.com/Monad65537/repoaudit/security/advisories/new](https://github.com/Monad65537/repoaudit/security/advisories/new)
(the repository's Security tab, "Report a vulnerability"; a GitHub account is required).

Please include the affected version, the operating system and Python version, the steps
to reproduce and the impact. Do not disclose vulnerability details in public issues, pull
requests, discussions or other public places before a fix or an advisory is published.

## What RepoAudit Is and Is Not

RepoAudit is a heuristic static auditor of repository hygiene. It is not a sandbox, an
isolation boundary, a malware scanner, a vulnerability scanner or a comprehensive secret
scanner. A passing result does not prove the absence of secrets or vulnerabilities, and
no independent security certification of RepoAudit has been performed.

## Security Scope

RepoAudit treats inspected repositories as untrusted input. The following behaviors are in
scope for security reports:

- execution of any code, script, hook or command from an inspected repository;
- network access of any kind;
- modification of an inspected repository, including writing reports inside it;
- following symbolic links, junctions or other reparse points out of an inspected
  repository, beyond the documented residual races below;
- disclosure of matched secret values in reports, logs or error messages;
- unbounded resource consumption caused by repository content.

RepoAudit's results are heuristic. A finding that RepoAudit fails to detect a secret or a
misconfiguration is a limitation, not a vulnerability, unless it contradicts the documented
behavior in [SPECIFICATION.md](SPECIFICATION.md).

## Known Limitations

These are documented limitations, not vulnerabilities (SPECIFICATION.md Section 12):

- **Windows time-of-check to time-of-use races (L9, L14, L17).** On Windows, traversal and
  reads are path-based because the platform offers no `O_NOFOLLOW` and no directory
  descriptors. A file or ancestor directory swapped for a link at the moment it is opened
  cannot be fully excluded; identity, size and modification-time checks reduce but do not
  eliminate this race, and opening a redirected path may touch an out-of-tree file before
  the identity check rejects it. External report output has a comparable residual race.
  On Linux and macOS, traversal and reads are descriptor-relative with `O_NOFOLLOW`.
  Auditing a tree that an adversary modifies concurrently is outside the supported use.
- **Filename disclosure (L16).** Secret redaction covers matched values only. File and
  directory names appear in reports in escaped form; a secret embedded in a name would be
  disclosed.
- **Pattern coverage (L2, L3).** The detector covers 13 documented patterns in the working
  tree; it does not inspect Git history.
