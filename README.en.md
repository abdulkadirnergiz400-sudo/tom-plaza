# TOM Plaza — local-first multi-agent orchestration (alpha)

TOM Plaza is an experimental Python project exploring observable, cost-aware and approval-driven AI workflows. Its documented MAS foundation combines capability-based model routing, fallback chains, output validation, consensus strategies, benchmark feedback and local memory.

## Getting started
The existing Turkish [README](README.md) documents the MAS demo:
```sh
python -m pip install -r requirements.txt
python main.py
python -m unittest discover -s tests
```
Python 3.10+ is documented for the MAS foundation. Optional alpha modules may have additional dependencies. The deterministic mock backend is intended to demonstrate orchestration without paid model access. Ollama and OpenAI-compatible endpoints are documented alternatives. The mock demo and smoke checks passed in the recorded CI runs; see docs/CORE_VALIDATION_REPORT.md for scope.

## Project status
Early-stage research and development; not production-ready. The repository also contains experimental departmental modules and approval-based operations. No claim of autonomous production operation, security certification, external adoption or guaranteed model quality is made.

## Proposed public core
Model routing, mock backend, task orchestration, validation, resilience, evaluation and synthetic examples are candidates for a separately reviewed public release. Task-graph and executor capabilities must be checked against the release commit before advertising them. Personal workflows, business data, credentials and private departmental integrations are outside the proposed public scope.

See [release checklist](docs/OPEN_SOURCE_READINESS.md) and [roadmap](docs/OSS_ROADMAP.md). The repository is publicly visible. Selected Core source files are covered by [MIT](LICENSE-CORE), with exact scope in [LICENSING.md](LICENSING.md). The standalone package remains a review candidate.

## BOBO Game Studios — practical use case
Yitik Bobo (Lost Star) is an independent 2D game concept about a fallen star recovering its identity and abilities. TOM Plaza's documented BOBO alpha provides a local SQLite design archive, revision history and duplicate prevention. It is a concrete example of project-scoped creative workflows, not a shipped game or a game engine. The proposed public Core would use synthetic game-development tasks to demonstrate planning, review and traceability without publishing BOBO's proprietary story, assets or game code.
