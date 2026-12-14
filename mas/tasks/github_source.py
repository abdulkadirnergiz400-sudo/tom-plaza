"""Anonymous, bounded GitHub GETs. No environment proxies, credentials or redirects."""
import base64
import hashlib
import http.client
import ipaddress
import json
import re
import socket
import ssl
import time
from datetime import datetime, timezone
from pathlib import PurePosixPath

from .review_source import ARCHIVES, MAX_FILE, MAX_FILES, MAX_TOTAL, pack, sha

HOST = "api.github.com"
SLUG = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}"
URL = re.compile(r"https://github\.com/([A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?)/(" + SLUG + ")")
OID = re.compile("[0-9a-f]{40}")
BUDGET = 6_000_000
LIMIT = 800_000


def repository(url):
    match = URL.fullmatch(url)
    if not match or "--" in match[1] or ".." in match[2] or match[2].lower().endswith((".git", ".")):
        raise ValueError("Expected https://github.com/owner/repository")
    return "/".join(match.groups())


def _oid(value):
    if not isinstance(value, str) or not OID.fullmatch(value):
        raise ValueError("Expected full Git object ID")
    return value


def intent(kind, url, commit, request):
    repository(url)
    if kind == "scout.resolve":
        if commit != "DEFAULT_REF_ONLY" or not re.fullmatch("[0-9a-f]{32}", request):
            raise ValueError("Invalid metadata intent")
    elif kind == "scout.fetch":
        _oid(commit)
        if request != "pinned":
            raise ValueError("Invalid snapshot intent")
    else:
        raise ValueError("Unknown intent")
    body = {"kind": kind, "url": url, "commit": commit, "request": request,
            "endpoints": (["metadata", "ref"] if kind == "scout.resolve" else
                          ["metadata", "commits", "trees", "blobs"]),
            "host": HOST, "method": "GET", "budget": BUDGET}
    return dict(body, intent=sha(pack(body)))


def _branch(value):
    if (not isinstance(value, str) or len(value) > 180 or not value
            or any(not re.fullmatch(SLUG, part) or ".." in part or part.endswith((".", ".lock"))
                   for part in value.split("/"))):
        raise ValueError("Unsupported branch")
    return value


class _HTTPS(http.client.HTTPSConnection):
    def __init__(self, timeout):
        super().__init__(HOST, port=443, timeout=timeout, context=ssl.create_default_context())

    def connect(self):
        # Validate the whole answer, then connect to the same numeric IPv4
        # address. Never hand a hostname back to a second DNS lookup.
        answers = socket.getaddrinfo(HOST, 443, socket.AF_INET, socket.SOCK_STREAM)
        addresses = [ipaddress.IPv4Address(a[4][0]) for a in answers]
        if not addresses or any(not ip.is_global or ip.is_multicast or ip.is_reserved
                                or ip.is_loopback or ip.is_link_local for ip in addresses):
            raise PermissionError("Non-public endpoint")
        ip = str(addresses[0])
        raw = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            raw.settimeout(self.timeout)
            raw.connect((ip, 443))
            if raw.getpeername()[:2] != (ip, 443):
                raise PermissionError("Peer mismatch")
            self.sock = self._context.wrap_socket(raw, server_hostname=HOST)
        except BaseException:
            raw.close()
            raise


class GitHub:
    def __init__(self, url):
        self.slug = repository(url)
        self.remaining = BUDGET
        self.calls = 0
        self.deadline = time.monotonic() + 120

    def get(self, operation, value=None):
        if operation == "metadata":
            path = ""
        elif operation == "ref":
            path = "/git/ref/heads/" + _branch(value)
        elif operation in ("commits", "trees", "blobs"):
            path = "/git/" + operation + "/" + _oid(value)
            if operation == "trees":
                path += "?recursive=1"
        else:
            raise PermissionError("Unknown operation")
        self.calls += 1
        left = self.deadline - time.monotonic()
        if left <= 0 or self.calls > MAX_FILES + 5 or self.remaining <= 0:
            raise TimeoutError("Request budget exhausted")
        conn = _HTTPS(min(10, left))
        try:
            conn.request("GET", "/repos/" + self.slug + path, headers={
                "User-Agent": "TOM-Plaza-Review", "Accept": "application/vnd.github+json",
                "Accept-Encoding": "identity"})
            response = conn.getresponse()
            if response.status != 200:
                raise OSError(f"GitHub HTTP {response.status}")
            if response.getheader("Content-Encoding", "identity") != "identity":
                raise ValueError("Encoded HTTP response")
            limit = min(LIMIT, self.remaining)
            if int(response.getheader("Content-Length", "0")) > limit:
                raise ValueError("Response too large")
            chunks = bytearray()
            while True:
                if time.monotonic() >= self.deadline:
                    raise TimeoutError("Review deadline exceeded")
                chunk = response.read1(min(65536, limit + 1 - len(chunks)))
                if not chunk:
                    break
                chunks.extend(chunk)
                if len(chunks) > limit:
                    raise ValueError("Response too large")
            self.remaining -= len(chunks)
            result = json.loads(chunks.decode("utf-8"))
            if type(result) is not dict:
                raise ValueError("Unexpected GitHub payload")
            return result
        finally:
            conn.close()


def _public(client):
    from tom_scout import Scout
    data = client.get("metadata")
    if (data.get("private") is not False or data.get("visibility") != "public"
            or not Scout.candidate_name(data.get("full_name"))
            or data["full_name"].lower() != client.slug.lower()):
        raise PermissionError("Public repository required")
    return data


def resolve(url):
    client = GitHub(url)
    branch = _branch(_public(client)["default_branch"])
    ref = client.get("ref", branch)
    if ref["ref"] != "refs/heads/" + branch or ref["object"]["type"] != "commit":
        raise ValueError("Unexpected ref")
    return {"url": url, "commit": _oid(ref["object"]["sha"]),
            "fetched_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def git_object(kind, raw):
    # Git's public object IDs use SHA-1. The local artifact store uses SHA-256.
    return hashlib.sha1(kind.encode() + b" %d\0" % len(raw) + raw, usedforsecurity=False).hexdigest()


def _paths(tree, expected):
    if tree["truncated"] is not False or tree["sha"] != expected or len(tree["tree"]) > 256:
        raise ValueError("Incomplete tree")
    seen = set()
    groups = {"": []}
    files = []
    total = 0
    for row in tree["tree"]:
        name = row["path"]
        parts = name.split("/")
        if (len(parts) > 12 or len(name) > 240 or name.casefold() in seen
                or any(p in ("", ".", "..") or p.lower() == ".git" or "\\" in p or ":" in p
                       or not p.isprintable() for p in parts)):
            raise ValueError("Unsafe or duplicate path")
        seen.add(name.casefold())
        mode = row["mode"]
        directory = mode == "040000" and row["type"] == "tree"
        if directory:
            groups.setdefault(name, [])
        elif mode in ("100644", "100755") and row["type"] == "blob":
            size = row["size"]
            if (type(size) is not int or not 0 <= size <= MAX_FILE or len(files) >= MAX_FILES
                    or PurePosixPath(name).suffix.lower() in ARCHIVES):
                raise ValueError("Unsupported file")
            total += size
            files.append(row)
        else:
            raise ValueError("Links, submodules and special files refused")
        parent, _, leaf = name.rpartition("/")
        entry = mode.lstrip("0").encode() + b" " + leaf.encode() + b"\0" + bytes.fromhex(_oid(row["sha"]))
        groups.setdefault(parent, []).append(((leaf + ("/" if directory else "")).encode(), entry))
    if not files or total > MAX_TOTAL:
        raise ValueError("Snapshot budget")
    roots = {"": expected}
    roots.update({r["path"]: r["sha"] for r in tree["tree"] if r["type"] == "tree"})
    for path, children in groups.items():
        if git_object("tree", b"".join(e for _, e in sorted(children))) != roots.get(path):
            raise ValueError("Tree digest mismatch")
    return files


def fetch(pin):
    client = GitHub(pin["url"])
    _public(client)
    commit = client.get("commits", _oid(pin["commit"]))
    if commit["sha"] != pin["commit"]:
        raise ValueError("Commit mismatch")
    root = _oid(commit["tree"]["sha"])
    files = _paths(client.get("trees", root), root)
    snapshot = {}
    for row in files:
        blob = client.get("blobs", row["sha"])
        if blob["sha"] != row["sha"] or blob["encoding"] != "base64" or blob["size"] != row["size"]:
            raise ValueError("Unexpected blob")
        raw = base64.b64decode("".join(blob["content"].splitlines()), validate=True)
        if len(raw) != row["size"] or git_object("blob", raw) != row["sha"]:
            raise ValueError("Blob digest mismatch")
        if (raw.removeprefix(b"\xef\xbb\xbf").lstrip().startswith(
                (b"version https://git-lfs.github.com/", b"version https://hawser.github.com/"))
                or b"\0" in raw or raw.startswith(b"PK\x03\x04")
                or any(byte < 32 and byte not in (9, 10, 13) for byte in raw)):
            raise ValueError("LFS or binary")
        raw.decode("utf-8")
        snapshot[row["path"]] = base64.b64encode(raw).decode("ascii")
    return pack(snapshot)


def inventory(snapshot):
    safe = {"README.md", "README", "README.txt", "LICENSE", "LICENSE.md", "docs/hardware.md"}
    return [{"file": name if name in safe else "path-sha256:" + sha(name.encode()),
             "sha256": sha(base64.b64decode(content))}
            for name, content in json.loads(snapshot).items()]
