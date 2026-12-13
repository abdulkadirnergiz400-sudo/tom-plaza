# Core candidate packaging
Version target: v0.1.0-alpha. Not an open-source release.

Run from the private checkout:
```sh
python scripts/export_core_candidate.py /tmp/tom-plaza-core-review.zip
```
The exporter copies exact tracked regular files from HEAD using a fixed allowlist; it excludes private history, departmental code and BOBO assets. It adds a minimal dependency list, review-only README and SHA-256 manifest. It does not inspect file contents for secrets or establish copyright ownership. Review every exported file and dependency, approve a license, and test the extracted candidate before creating a clean public repository. Never publish the review ZIP or its private source commit metadata unchanged.
