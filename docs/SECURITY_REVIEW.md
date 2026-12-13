# Security review plan
Status: not audited; no assurance of security.

Review network destinations, credentials, prompt injection, untrusted model output, filesystem boundaries, subprocess execution, approval semantics and project isolation. Treat outputs as data, not executable commands. Require explicit authorization for external side effects. Approval flags alone do not establish identity. Review configuration and all history for secrets; rotate exposed keys. Test traversal, symlinks, cross-project access and failure behavior where applicable. Document skips and platform limitations.

For the public Core, establish a private vulnerability reporting channel before release. Do not publish credentials or exploit details in public issues.
