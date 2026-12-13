# Core dependency and licensing review — 2026-12-13

Core runtime dependency: PyYAML 6.0.4, MIT license according to https://pypi.org/project/PyYAML/6.0.4/. The candidate exporter pins this version; rerun CI on the changed candidate. Snyk reports no known direct vulnerabilities for this version at https://security.snyk.io/package/pip/pyyaml/6.0.4; this is a point-in-time third-party finding, not an audit of installed artifacts. Preserve applicable third-party notices and inspect bundled components before distribution. Full private-project dependencies are outside this minimal Core review.

The owner approved the scoped MIT license in LICENSE-CORE and LICENSING.md. The repository is public. This does not establish third-party provenance or ownership of every source file. BOBO and departmental code remain outside the grant. See PROVENANCE_AND_MODEL_REVIEW.md for the Git history and source notice review, limits, and outstanding evidence.

Program guidance: https://developers.openai.com/community/codex-for-oss and https://openai.com/form/codex-for-oss/. The program prioritizes important open-source maintenance; early-stage projects should describe actual contributions honestly and acceptance is not guaranteed. Do not submit confidential material. See https://learn.chatgpt.com/docs/codex-for-oss-terms.
