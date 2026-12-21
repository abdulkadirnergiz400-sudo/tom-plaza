"""Public-only Academy evidence. No inbox, network, tools or executable content."""
import base64
import json

from .review_source import index, pack, render, sha

VERSION = "public-academy-v1-"
KIND = "academy.public_index"
TEMPLATE = "Scout → Forge → Academy"
FILES = ("README.md", "README.txt", "README", "docs/hardware.md")


def coordinated(scope):
    return scope[0].startswith("scout-ui-") and scope[1].startswith(VERSION)


def blocked(snapshot, security):
    """Bind the Forge file map to this exact snapshot, before any transfer."""
    entries = json.loads(snapshot)
    hashes = {name: sha(base64.b64decode(raw, validate=True)) for name, raw in entries.items()}
    expected = sha(json.dumps(hashes, sort_keys=True).encode())
    scan = json.loads(security)
    if (scan["digest"] != expected or scan["files"] != len(entries)
            or not isinstance(scan["p0"], list)):
        raise ValueError("Forge evidence mismatch")
    return bool(scan["p0"])


def extract(snapshot, security):
    from .academy_review import _claim

    if blocked(snapshot, security):
        raise PermissionError("Forge review required")
    entries = json.loads(snapshot)
    # Only pass the named public documents to the shared document index.
    allowed = {name: entries[name] for name in (*FILES, "LICENSE", "LICENSE.md") if name in entries}
    docs = json.loads(index(pack(allowed)))
    claims = []
    seen = set()
    for name in FILES:
        if name not in allowed:
            continue
        raw = base64.b64decode(allowed[name], validate=True)
        docs["sources"][name] = sha(raw)
        for number, line in enumerate(raw.decode("utf-8-sig").splitlines(), 1):
            match = _claim(line)
            if match and match not in seen:
                seen.add(match)
                claims.append([name, number, *match])
    docs["academy"] = {"claims": claims, "snapshot": sha(snapshot), "forge": sha(security)}
    return pack(docs)


def report(identity, security, documents):
    docs = json.loads(documents)
    proof = docs["academy"]
    if (proof["snapshot"] != json.loads(identity)["sha256"]
            or proof["forge"] != sha(security) or json.loads(security)["p0"]):
        raise ValueError("Unbound evidence")
    titles = {"risk": "Risk", "capability": "Yetenek", "license": "Lisans"}
    lines = ["", "## Academy · Herkese açık belge beyanları", "",
             "Beyanlar işlev testi veya dağıtım izni sağlamaz."]
    for name, number, group, label in proof["claims"]:
        lines.append(f"- {titles[group]}: {label} [{name}, satır {number}]")
    if not proof["claims"]:
        lines.append("Desteklenen bir yetenek, risk veya lisans beyanı bulunamadı.")
    return render(identity, security, documents) + ("\n".join(lines) + "\n").encode()
