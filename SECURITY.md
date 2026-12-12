# Security Policy

## Project Status

RepoAudit is under development and has not been released. No version is currently
supported for production use, and no security fixes are provided for development builds.

## Supported Versions

| Version | Supported |
|---|---|
| Unreleased development builds | No |

This table will be updated when the first version is released.

## Reporting a Vulnerability

A private vulnerability reporting channel has not been established yet. It will be
documented in this file before the first release.

Until then, please do not disclose vulnerability details in public issues, pull requests or
discussions. If you have found a vulnerability, contact the maintainer privately through
the platform where you obtained the project, without including exploit details in any
public message.

## Security Scope

RepoAudit treats inspected repositories as untrusted input. The following behaviors are in
scope for security reports:

- execution of any code, script, hook or command from an inspected repository;
- network access of any kind;
- modification of an inspected repository, including writing reports inside it;
- following symbolic links, junctions or other reparse points out of an inspected
  repository;
- disclosure of matched secret values in reports, logs or error messages;
- unbounded resource consumption caused by repository content.

RepoAudit's results are heuristic. A finding that RepoAudit fails to detect a secret or a
misconfiguration is a limitation, not a vulnerability, unless it contradicts the documented
behavior in [SPECIFICATION.md](SPECIFICATION.md).
