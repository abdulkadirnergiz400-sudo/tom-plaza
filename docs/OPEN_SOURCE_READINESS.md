# Open-source release gates

Status: preparation only. Keep the existing repository private.

- [ ] Inventory source, tests, assets, dependencies and commit history.
- [ ] Select a minimal Core allowlist; exclude personal archives, departmental business logic, account integrations, databases, logs and real configuration.
- [ ] Review source and history for secrets, personal data, proprietary prompts and third-party material; rotate any exposed credentials.
- [ ] Confirm copyright ownership and dependency/license compatibility; obtain owner approval for a license (MIT or Apache-2.0 are candidates, not adopted).
- [ ] Create a separate clean public repository from reviewed files, not a fork or visibility change of the private repository.
- [ ] Provide synthetic fixtures, sample configuration, reproducible installation and a mock-only demo.
- [ ] Run tests and CI against the exact release commit; record results and skipped tests honestly.
- [ ] Document threat model, approval boundaries, limitations and a private vulnerability reporting route.
- [ ] Confirm owner approval of public contents and licensing before publishing.
- [ ] Verify current Codex for Open Source eligibility and submit truthful application using the actual public repository URL.

## Release policy
No secrets, real personal data, private business plans, or private history should be copied. Approval flags are not authentication. No automated execution or security guarantee should be advertised without supporting evidence.
