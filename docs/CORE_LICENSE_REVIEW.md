# Core dependency and licensing review — 2026-12-13

Core runtime dependency: PyYAML 6.0.4, MIT license according to https://pypi.org/project/PyYAML/6.0.4/. The candidate exporter pins this version; rerun CI on the changed candidate. Snyk reports no known direct vulnerabilities for this version at https://security.snyk.io/package/pip/pyyaml/6.0.4; this is a point-in-time third-party finding, not an audit of installed artifacts. Preserve applicable third-party notices and inspect bundled components before distribution. Full private-project dependencies are outside this minimal Core review.

Proposed project license: MIT, subject to owner confirmation of copyright and third-party provenance for every exported source file. No LICENSE has been adopted. Do not grant rights over BOBO or private departmental code. A fresh public repository must contain only approved files, a public README, applicable license and notices, and independently reproducible tests. Do not publish private manifests or private commit identifiers.

Program guidance: https://developers.openai.com/community/codex-for-oss and https://openai.com/form/codex-for-oss/. The program prioritizes important open-source maintenance; early-stage projects should describe actual contributions honestly and acceptance is not guaranteed. Do not submit confidential material. See https://learn.chatgpt.com/docs/codex-for-oss-terms.
