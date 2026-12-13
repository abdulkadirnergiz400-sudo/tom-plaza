# Reviewer evidence (pre-release)
The following paths were inspected on main on 2026-12-13. This is source inspection, not a test result or full security audit.

| Claim | Source | Limitation |
|---|---|---|
| Capability-based routing | mas/routing/router.py | Keyword classifier; scoring and selection need runtime verification |
| Mock and model adapter interface | mas/llm/backends.py | Mock is not a real LLM; network adapters require separate review |
| End-to-end example | main.py | Uses config.yaml and local state; not rerun |
| Smoke checks | tests/test_smoke.py | Five standalone functions; unittest discovery alone does not run these |
| Dependencies | requirements.txt | PyYAML and pypdf; full optional dependency inventory pending |
| BOBO archive | README.md | Documented alpha only; implementation not yet independently reviewed |

## Reproduction commands (pending execution)
In an isolated checkout with reviewed mock-only configuration:
```sh
python -m pip install -r requirements.txt
python tests/test_smoke.py
python -m unittest discover -s tests
python main.py
```
Record exact commit, Python/OS versions, exit codes, failures and skips. Do not treat mock results as real model performance. No external users, downloads, security certification or program acceptance are claimed.

## Publication blockers
LICENSE and .gitignore were not found on main at the inspected paths. Full repository inventory, history/secret scan, licensing approval, clean Core extraction and runtime checks remain outstanding.
