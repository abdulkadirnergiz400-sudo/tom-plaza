"""Private text evidence plus optional, separately approved public Scout input."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import stat
import unicodedata

from tom_academy import Academy
from tom_forge import Forge
from mas.artifacts import ArtifactStore, IntegrityError
from mas.artifacts.store import _check_path
from .approval import ApprovalGate, principal
from .executor import Result
from .graph import TaskGraph
from .models import TaskStatus
from .pipeline import _review, github_review
from .review_source import index, local, pack, sha

MAX_BYTES = 65536
MAX_TOTAL = 262144
MAX_FILES = 32
MAX_DEPTH = 4
# Only these labels can reach the report. Unknown prose remains private.
CLAIMS = {
    "yetenek: sözcük sayımı": ("capability", "Metindeki sözcükleri sayma"),
    "yetenek: metin arama": ("capability", "Metin içinde arama"),
    "yetenek: csv içe aktarma": ("capability", "CSV dosyalarından veri alma"),
    "yetenek: pdf okuma": ("capability", "PDF belgelerini okuma"),
    "yetenek: çevrimdışı çalışma": ("capability", "Çevrimdışı kullanım"),
    "risk: kişisel veri": ("risk", "Kişisel veri işleme riski"),
    "risk: ağ erişimi": ("risk", "Ağ erişimi gereksinimi"),
    "risk: veri kaybı": ("risk", "Veri kaybı riski"),
    **{"lisans: " + name.lower(): ("license", name)
       for name in ("MIT", "Apache-2.0", "BSD-3-Clause", "GPL-3.0-only", "MPL-2.0")},
}


def scope(project):
    if (not re.fullmatch("[a-z0-9][a-z0-9_-]{0,47}", project)
            or re.fullmatch("con|prn|aux|nul|com[0-9]|lpt[0-9]", project)):
        raise ValueError("Invalid project key")
    return "academy-" + sha(project.encode()), "academy-v1"


def _workspace(path):
    root = local(path)
    home = Path.home()
    if root == Path(root.anchor) or root in {home, home.parent, *(
            home / name for name in ("Desktop", "Documents", "Downloads", "Pictures"))}:
        raise PermissionError("Use a dedicated local workspace")
    if os.name == "nt":
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(root.anchor) != 3:
            raise PermissionError("Fixed local drive required")
    elif root.parts[1:2] in (("media",), ("mnt",)) or root.parts[1:3] == ("run", "media"):
        raise PermissionError("Mounted media not accepted")
    return root


def _read(root):
    if not _check_path(root).is_dir() or os.path.ismount(root):
        raise PermissionError("Project inbox required")
    pending = [root]
    result = {}
    total = count = 0
    while pending:
        folder = _check_path(pending.pop())
        with os.scandir(folder) as children:
            for child in children:
                path = _check_path(Path(child.path))
                relative = path.relative_to(root)
                count += 1
                if (count > 96 or len(relative.parts) > MAX_DEPTH or len(str(relative)) > 240
                        or ":" in child.name or "\\" in child.name or not child.name.isprintable()):
                    raise ValueError("Inbox limits exceeded")
                info = path.lstat()
                if stat.S_ISDIR(info.st_mode):
                    if os.path.ismount(path):
                        raise PermissionError("Mounted directory refused")
                    pending.append(path)
                    continue
                if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                        or path.suffix.lower() not in (".txt", ".md")
                        or info.st_size > MAX_BYTES or len(result) >= MAX_FILES):
                    raise ValueError("Unsupported or oversized document")
                with _check_path(path).open("rb") as stream:
                    if not os.path.samestat(info, os.fstat(stream.fileno())):
                        raise PermissionError("Document changed")
                    raw = stream.read(MAX_BYTES + 1)
                total += len(raw)
                if len(raw) > MAX_BYTES or total > MAX_TOTAL or b"\0" in raw:
                    raise ValueError("Text budget exceeded")
                name = unicodedata.normalize("NFC", relative.as_posix()).casefold()
                if name in result:
                    raise ValueError("Ambiguous document reference")
                result[name] = raw
    if not result:
        raise ValueError("Empty inbox")
    return result


def _text(raw):
    file_hash, text = Academy.text_source(raw)
    text = unicodedata.normalize("NFC", text.removeprefix("\ufeff")
                                 .replace("\r\n", "\n").replace("\r", "\n"))
    if not text.strip() or any(ord(c) < 32 and c not in "\n\t" for c in text):
        raise ValueError("Readable UTF-8 document required")
    return file_hash, text


def _claim(line):
    text = line.strip()
    # Retain ASCII SPDX spelling, then try Turkish dotted/dotless I.
    return (CLAIMS.get(text.casefold().replace("i\u0307", "i"))
            or CLAIMS.get(text.translate(str.maketrans("Iİ", "ıi")).casefold()))


class Evidence:
    request = None
    def __init__(self, project, root):
        self.scope = scope(project)
        self.files = {}
        self.catalog = {}
        for name, raw in sorted(_read(root).items()):
            file_hash, text = _text(raw)
            ident = sha(pack([self.scope, name, file_hash]))
            alias = "doc-" + ident[:16]
            if alias in self.files:
                raise IntegrityError("Document identifier collision")
            self.files[alias] = raw
            self.catalog[alias] = {"id": ident, "file_sha256": file_hash,
                                   "text_sha256": sha(text.encode())}
        self.digest = sha(pack(self.catalog))

    def _scan(self, snapshot):
        files = dict(self.files)
        if snapshot:
            for path, data in json.loads(snapshot).items():
                files["repo-" + sha(path.encode())] = base64.b64decode(data, validate=True)
        report = Forge.inspect_files(files)
        return pack({"digest": report["digest"], "files": len(files),
                     "manual": sorted(report["flags"]), "status": report["status"]})

    def _index(self, snapshot):
        rows = []
        for alias, raw in self.files.items():
            _, text = _text(raw)
            seen = set()
            for number, line in enumerate(text.split("\n"), 1):
                claim = _claim(line)
                if claim and claim not in seen:
                    seen.add(claim)
                    group, label = claim
                    rows.append({"doc": alias, "line": number, "group": group, "label": label})
                    if len(rows) > 96:
                        raise ValueError("Too many evidence rows")
        public = json.loads(index(snapshot)) if snapshot else {}
        return pack({"sources": self.catalog, "evidence": rows, "public": public,
                     "hardware": public.get("hardware"), "license": public.get("license", "missing")})

    def stages(self, stage, snap, snapshot):
        inventory = pack(self.catalog)
        catalog = stage("academy.review" if self.request else "academy.catalog",
                        "search_results", (), lambda *_: Result(inventory),
                        inventory, params=self.request or {"set": self.digest})
        parents = (catalog, snap) if snap else (catalog,)
        scan = stage("forge.scan", "security_report", parents,
                     lambda data, _: Result(self._scan(data[1] if snap else None)), self._scan(snapshot))
        docs = stage("academy.index", "indexed_text", (*parents, scan),
                     lambda data, _: Result(self._index(data[1] if snap else None)), self._index(snapshot))
        return catalog, scan, docs

    def rebuild(self, identity, snapshot):
        return self.render(identity, self._scan(snapshot), self._index(snapshot))

    def render(self, identity, security, documents):
        source, scan, docs = map(json.loads, (identity, security, documents))
        if docs["sources"] != self.catalog:
            raise IntegrityError("Source catalog mismatch")
        sections = {"capability": [], "license": [], "risk": []}
        for row in docs["evidence"]:
            _, text = _text(self.files[row["doc"]])
            lines = text.split("\n")
            n = row["line"]
            if (type(n) is not int or not 1 <= n <= len(lines)
                    or _claim(lines[n-1])
                    != (row["group"], row["label"])):
                raise IntegrityError("Invalid evidence line")
            group, label = row["group"], row["label"]
            sections[group].append(f"- {label} [{row['doc']}, satır {n}]")
        public = docs["public"]
        lines = ["# Proje değerlendirmesi", "",
                 f"Academy belge sayısı: {len(self.catalog)}. Belge kümesi: {self.digest[:16]}.", ""]
        if public:
            lines.extend([f"Scout kaynağı: {source['source']}", "",
                          f"Sabit commit: {source['commit']}", ""])
            if public["purpose"]:
                path, n, purpose = public["purpose"]
                sections["capability"].append(f"- README beyanı: {purpose} [{path}, satır {n}]")
            if public["license"] != "missing":
                result = ("Örnek MIT metniyle eşleşti" if public["license"] == "sample_mit"
                          else "Lisans dosyası bulundu, kapsamı belirsiz")
                sections["license"].append(f"- {result} [Scout, {source['commit'][:12]}, lisans denetimi]")
            else:
                sections["license"].append(
                    f"- Depo lisansı bilinmiyor. Kök dizinde kanıt yok [Scout, {source['commit'][:12]}].")
        else:
            lines.extend(["Scout için depo belirtilmedi. Depo içeriği bilinmiyor.", ""])
        lines.extend(["## Belgelerde belirtilen yetenekler", "",
                      *(sections["capability"] or ["Kanıt yok."]), "",
                      "Beyanlar işlev testiyle doğrulanmadı. Yalnız desteklenen ifadeler tarandı.", "",
                      "## Lisans", "", *(sections["license"] or ["Bilinmiyor. Lisans için kanıt yok."]),
                      "", "Belge beyanı dağıtım izni sağlamaz.", "",
                      "## Riskler ve Forge bulguları", "",
                      *(sections["risk"] or ["Belge kaynaklı risk beyanı için kanıt yok."]), "",
                      f"Forge {scan['files']} dosya taradı. Tarama özeti: {scan['digest'][:16]}.", ""])
        if scan["manual"]:
            lines.extend(f"- Manuel inceleme gerekli [{ref}, Forge]" for ref in scan["manual"])
        else:
            lines.append("Forge kurallarıyla eşleşen kalıp bulunmadı.")
        lines.extend(["", "Statik analiz kötü amaçlı kod bulunmadığını garanti etmez.", "",
                      "## Sonraki adımlar", ""])
        if scan["manual"]:
            lines.append("1. İşaretlenen dosyaları çalıştırmadan inceleyin.")
        step = 2 if scan["manual"] else 1
        lines.extend([f"{step}. Yetenekleri kontrollü bir ortamda doğrulayın.",
                      f"{step+1}. Dağıtımdan önce hak sahibinden lisans kapsamını doğrulayın."])
        return ("\n".join(lines) + "\n").encode()


def assess(workspace, project, *, url=None, gate=None, ollama_model=None, submission=None):
    workspace = _workspace(workspace)
    if submission is None:
        scope(project)
        evidence = Evidence(project, workspace / "inbox" / project)
    else:
        from . import submission as bridge
        ident, bound, params = submission
        if (url is not None or ollama_model is not None or gate is not None
                or workspace != bridge.workspace() or project != params["project"]):
            raise ValueError
        evidence = bridge.evidence(workspace, project)
        if bridge.intent(project, params["goal"], evidence.digest) != (bound, params):
            raise ValueError
        gate = ApprovalGate({(*bound, "deliver"): {principal()}})
    if url is not None:
        return github_review(url, workspace, gate=gate, ollama_model=ollama_model, academy=evidence)
    store = ArtifactStore(workspace, max_artifact_bytes=4_000_000, max_read_bytes=6_000_000)
    graph = TaskGraph(store, *(bound if submission is not None else evidence.scope))
    if submission is not None:
        bridge.bind(graph, evidence, ident, params)
    identity = pack({"source": "academy/" + evidence.digest[:16], "sha256": evidence.digest})
    return _review(graph, workspace, gate, None, identity, evidence.digest,
                   ollama_model=ollama_model, academy=evidence)


def main():
    import sys
    if sys.argv[1:2] == ["--submission"]:
        from .submission import run
        try:
            if len(sys.argv) != 3:
                raise ValueError
            state, _ = run(sys.argv[2])
        except (Exception, KeyboardInterrupt):
            raise SystemExit("İnceleme durdu. Kayıt ve belgeleri kontrol edin.") from None
        print(state.value)
        raise SystemExit(0 if state == TaskStatus.SUCCEEDED else 1)
    parser = argparse.ArgumentParser(description="Academy + Scout + Forge")
    parser.add_argument("workspace")
    parser.add_argument("project")
    parser.add_argument("--github")
    parser.add_argument("--ollama")
    args = parser.parse_args()
    kinds = ["deliver"]
    if args.github:
        kinds.extend(("scout.resolve", "scout.fetch"))
    if args.ollama:
        from .ollama import allowed
        allowed(args.ollama)
        kinds.append("ollama.suggest")
    gate = ApprovalGate({(*scope(args.project), kind): {principal()} for kind in kinds})
    try:
        state, target = assess(args.workspace, args.project, url=args.github, gate=gate,
                               ollama_model=args.ollama)
    except (OSError, ValueError, RuntimeError):
        parser.exit(2, "Review stopped. Check private inbox, permissions and limits.\n")
    print(state.value)
    if state != TaskStatus.SUCCEEDED:
        raise SystemExit(1)
    print((target / "rapor.md").relative_to(local(args.workspace)))
    print((target / "manifest.json").relative_to(local(args.workspace)))


if __name__ == "__main__":
    main()
