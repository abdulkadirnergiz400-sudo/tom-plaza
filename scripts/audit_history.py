"""Limited credential-pattern scan of all locally reachable Git blobs.
Never prints matching text, filenames or credentials in public CI logs.
"""
import re
import subprocess

PATTERNS = (
    re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(rb"\b(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[A-Z0-9]{16})\b"),
    re.compile(rb"\b[0-9]{5,20}:[A-Za-z0-9_-]{30,100}\b"),
)
def git(*args):
    return subprocess.check_output(["git", *args])

def main():
    objects = {line.split(b" ", 1)[0] for line in git("rev-list", "--objects", "--all").splitlines()}
    scanned = flagged = oversized = 0
    for oid in sorted(objects):
        ref = oid.decode("ascii")
        if git("cat-file", "-t", ref).strip() != b"blob":
            continue
        if int(git("cat-file", "-s", ref)) > 20 * 1024 * 1024:
            oversized += 1
            continue
        data = git("cat-file", "blob", ref)
        scanned += 1
        flagged += any(pattern.search(data) for pattern in PATTERNS)
    print(f"Unique reachable blobs scanned: {scanned}; flagged: {flagged}; oversized: {oversized}")
    return int(bool(flagged or oversized))

if __name__ == "__main__":
    raise SystemExit(main())
