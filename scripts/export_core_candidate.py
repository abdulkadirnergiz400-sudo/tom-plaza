"""Create a private review candidate from exact tracked files, never publish it."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess  # nosec B404 - local Git export only
import shutil
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "main.py", "config.yaml", ".gitignore",
    "mas/__init__.py", "mas/config.py",
    "mas/agents/__init__.py", "mas/agents/agent.py", "mas/agents/catalog.py",
    "mas/decision/__init__.py", "mas/decision/consensus.py",
    "mas/evaluation/__init__.py", "mas/evaluation/benchmark.py",
    "mas/llm/__init__.py", "mas/llm/backends.py",
    "mas/memory/__init__.py", "mas/memory/store.py",
    "mas/orchestration/__init__.py", "mas/orchestration/orchestrator.py",
    "mas/resilience/__init__.py", "mas/resilience/errors.py",
    "mas/routing/__init__.py", "mas/routing/router.py",
    "mas/telemetry/__init__.py", "mas/telemetry/metrics.py",
    "scripts/verify_oss_demo.py", "tests/test_smoke.py",
)
def git(*args):
    executable = shutil.which("git")
    if not executable:
        raise RuntimeError("Git required")
    return subprocess.check_output([str(Path(executable).resolve()), "-C", str(ROOT), *args], shell=False, timeout=60)  # nosec B603 - fixed Git commands and tracked allowlist

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.is_relative_to(ROOT):
        raise ValueError("Output must be outside the private checkout")
    commit = git("rev-parse", "HEAD").decode().strip()
    payload = {}
    for name in FILES:
        record = git("ls-tree", commit, "--", name).decode().strip()
        if not record.startswith("100644 blob ") and not record.startswith("100755 blob "):
            raise ValueError(f"Missing or nonregular tracked file: {name}")
        payload[name] = git("show", f"{commit}:{name}")
    payload["requirements.txt"] = b"PyYAML==6.0.4\n"
    payload["README.md"] = b"# TOM Plaza Core v0.1.0-alpha candidate\n\nPRIVATE REVIEW ONLY. No license or publication approval yet.\n\nInstall: python -m pip install -r requirements.txt\nVerify: python scripts/verify_oss_demo.py\nSmoke: python tests/test_smoke.py\n\nMock workflows only; no semantic quality or security assurance. BOBO is a private game-development use case; its assets and code are excluded.\n"
    manifest = {"status": "private-review-only", "source_commit": commit,
                "files": {name: hashlib.sha256(data).hexdigest() for name, data in sorted(payload.items())}}
    payload["CANDIDATE_MANIFEST.json"] = json.dumps(manifest, indent=2).encode()
    with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(payload.items()):
            archive.writestr(name, data)
    print(f"Private review candidate: {len(payload)} files; {commit}")

if __name__ == "__main__":
    main()
