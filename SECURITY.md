# Security Policy

## Project Status

RepoAudit 0.1.0 is a release candidate and has not been published. No version is
supported for production use yet, and no security fixes are provided for unreleased
builds.

## Supported Versions

| Version | Supported |
|---|---|
| 0.1.0 (release candidate, unpublished) | No |

This table will be updated when 0.1.0 is released.

## Reporting a Vulnerability

A private vulnerability reporting channel is **not active yet**. The intended channel is
GitHub private vulnerability reporting for this repository. GitHub offers it only for
public repositories, so it can be enabled only when the repository is published; it will
be enabled, and this section updated with the link, before the first release.

Until then, please do not disclose vulnerability details in public issues, pull requests,
discussions or other public places. If you have found a vulnerability, contact the
maintainer privately through the platform where you obtained the project, without
including exploit details in any public message.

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
