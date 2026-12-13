# Candidate Core release manifest
Review-only allowlist candidates, not authorization to publish:
- mas/routing/, mas/llm/, mas/resilience/, mas/decision/, mas/evaluation/, mas/orchestration/, mas/telemetry/, mas/agents/ and minimal generic memory interfaces
- main.py, sanitized mock-only configuration, required package initializers and selected synthetic tests
- English README, approved license, security and contribution instructions

Resolve transitive imports and dependency licenses before export. Exclude everything not explicitly approved, including BOBO source/assets, departmental modules, real memory, SQLite databases, logs, credentials and private history. Use a clean repository with no inherited Git metadata. Verify the exported file list and test the exact exported commit before publication.
