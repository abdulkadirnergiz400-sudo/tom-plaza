"""Local UTF-8 snapshots. No checkout, unpacking, dynamic imports or commands."""
import base64
import hashlib
import json
import os
import re
import stat
from pathlib import Path

from mas.artifacts.store import _check_path
from tom_forge import Forge

MAX_FILE = 512_000
MAX_TOTAL = 2_000_000
MAX_FILES = 128
ARCHIVES = {".zip", ".tar", ".gz", ".7z", ".rar", ".whl", ".epub", ".xz", ".bz2"}
MIT_SAMPLE = "ec89ffc54ea8c9eb188f33519895d3dd500fe3357d227d5ddee9ba1c81ec58f9"


def pack(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def local(path):
    path = Path(path)
    if (".." in path.parts or str(path).startswith(("//", "\\\\"))
            or (path.drive and not path.is_absolute())):
        raise ValueError("Local paths without traversal required")
    return _check_path(path.absolute())


def capture(source):
    root = local(source)
    if not root.is_dir():
        raise ValueError("Snapshot directory required")
    entries = {}
    pending = [root]
    count = total = 0
    while pending:
        directory = _check_path(pending.pop())
        with os.scandir(directory) as children:
            for child in children:
                path = _check_path(Path(child.path))
                relative = path.relative_to(root)
                count += 1
                if count > 256 or len(relative.parts) > 12 or len(str(relative)) > 240:
                    raise ValueError("Directory limit")
                if any(c in child.name for c in ("\\", ":")) or child.name.lower() == ".git":
                    raise ValueError("Use an exported source directory without VCS metadata")
                info = path.lstat()
                if stat.S_ISDIR(info.st_mode):
                    pending.append(path)
                    continue
                if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                        or path.suffix.lower() in ARCHIVES):
                    raise ValueError("Only regular unlinked text files are allowed")
                if len(entries) >= MAX_FILES or info.st_size > MAX_FILE:
                    raise ValueError("File limit")
                with _check_path(path).open("rb") as stream:
                    raw = stream.read(MAX_FILE + 1)
                total += len(raw)
                if len(raw) > MAX_FILE or total > MAX_TOTAL:
                    raise ValueError("Byte limit")
                if b"\x00" in raw or raw.startswith(b"PK\x03\x04"):
                    raise ValueError("Binary data refused")
                raw.decode("utf-8")
                entries[relative.as_posix()] = base64.b64encode(raw).decode("ascii")
    if not entries:
        raise ValueError("No files")
    return pack(entries)


def inspect(snapshot):
    entries = {name: base64.b64decode(data, validate=True)
               for name, data in json.loads(snapshot).items()}
    result = Forge.inspect_files(entries)
    # Forge emits flags, not severity. The pipeline treats each as a review stop.
    return pack({"files": len(entries), "digest": result["digest"],
                 "p0": sorted(result["files"][name] for name in result["flags"])})


# A closed vocabulary avoids copying names, secrets and embedded instructions.
PURPOSES = {
    "count words in utf-8 text files.": "UTF-8 metin dosyalarındaki sözcükleri sayar.",
    "convert csv to json.": "CSV verilerini JSON biçimine dönüştürür.",
    "count lines in text files.": "Metin dosyalarındaki satırları sayar.",
    "metin dosyalarındaki kelimeleri sayar.": "Metin dosyalarındaki kelimeleri sayar.",
}


def _purpose(text):
    if text in PURPOSES:
        return PURPOSES[text]
    # Only emit controlled labels, never the matched free text.
    for pattern, label in (
        (r"\bconvert(?:s|ing)? csv (?:files )?to json\b", "CSV verilerini JSON biçimine dönüştürür."),
        (r"\b(?:count(?:s|ing)? words|word count(?:er)?)\b", "Metindeki sözcükleri sayar."),
        (r"\b(?:markdown to html|convert(?:s)? markdown to html)\b", "Markdown metnini HTML biçimine dönüştürür."),
        (r"\b(?:resize images|image resizer)\b", "Görüntüleri yeniden boyutlandırır."),
    ):
        if len(text) <= 300 and re.match(r"^(?:(?:this (?:project|tool)|it) |a )?" + pattern, text):
            return label
    return None


def index(snapshot):
    entries = json.loads(snapshot)
    evidence = {"purpose": None, "hardware": None, "license": "missing", "sources": {}}
    license_files = [p for p in entries if "/" not in p and p.lower().startswith(("license", "copying"))]
    if license_files:
        evidence["license"] = "uncertain"
        if len(license_files) == 1:
            raw = base64.b64decode(entries[license_files[0]])
            evidence["sources"]["license"] = sha(raw)
            if sha(b" ".join(raw.split())) == MIT_SAMPLE:
                evidence["license"] = "sample_mit"
    for path, role in (("README.md", "README.md"), ("README.txt", "README.txt"),
                       ("docs/hardware.md", "docs/hardware.md")):
        if path not in entries:
            continue
        raw = base64.b64decode(entries[path])
        evidence["sources"][role] = sha(raw)
        for number, line in enumerate(raw.decode("utf-8-sig").splitlines(), 1):
            text = line.strip().casefold()
            if role.startswith("README") and not evidence["purpose"]:
                purpose = _purpose(text)
                if purpose:
                    evidence["purpose"] = [role, number, purpose]
            if re.fullmatch(r"(?:tested on|test edildi): 4 gb vram[,;] 16 gb ram\.?", text):
                evidence["hardware"] = [role, number]
    return pack(evidence)


def render(identity, security, documents):
    repo = json.loads(identity)
    scan = json.loads(security)
    docs = json.loads(documents)
    lines = ["# GitHub proje incelemesi" if "commit" in repo else "# Yerel proje incelemesi", "",
             "Kaynak: `" + repo["source"] + "`", "", "Snapshot SHA-256: `" + repo["sha256"] + "`", "",
             "## Projenin amacı", ""]
    if "commit" in repo:
        lines[3:3] = ["Commit: `" + repo["commit"] + "`", "",
                      "İlk metadata alımı (UTC): " + repo["fetched_utc"], "",
                      f"Alınan dosya sayısı: {len(repo['files'])}. Hariç tutulan dosya yok.",
                      "Dosya özetleri manifestte yer alır.", ""]
        lines.append("Amaç sınırlı ifade eşlemesiyle aranır. Tam anlamsal analiz yapılmaz.")
    if docs["purpose"]:
        file, line, description = docs["purpose"]
        lines.append(f"{description} [{file}, satır {line}]")
    else:
        lines.append("README içinde desteklenen biçimde bir amaç ifadesi bulunamadı.")
    lines.extend(["", "## Lisans ve donanım", ""])
    lines.append({
        "missing": "Lisans belirsiz. Kök dizinde lisans dosyası bulunamadı.",
        "uncertain": "Lisans dosyası bulundu. Kapsamı belirsiz.",
        "sample_mit": "Lisans bulundu. Metin örnek MIT lisansıyla eşleşiyor. [license]",
    }[docs["license"]])
    lines.append("")
    if docs["hardware"]:
        file, line = docs["hardware"]
        claim = ("4 GB VRAM ve 16 GB RAM uyumluluğu belgede iddia ediliyor."
                 if "commit" in repo else "4 GB VRAM ve 16 GB RAM için belge kanıtı var.")
        lines.append(f"{claim} [{file}, satır {line}] "
                     "Bu incelemede donanım testi yapılmadı.")
    else:
        lines.append("4 GB VRAM ve 16 GB RAM uyumluluğu için belge kanıtı yok.")
    lines.extend(["", "## Forge statik incelemesi", "",
                  f"{scan['files']} dosya tarandı."])
    if scan["p0"]:
        lines.append(f"P0 incelemesi gerekiyor. Forge {len(scan['p0'])} dosyada riskli kalıp buldu.")
        lines.extend("- İşaretli dosya SHA-256: " + digest for digest in scan["p0"])
    else:
        lines.append("Forge'un aradığı riskli kalıplara rastlanmadı.")
    lines.extend(["Kod çalıştırılmadı. Statik tarama güvenlik garantisi vermez.",
                  "", "## Sonraki manuel inceleme", "",
                  "Dış yayın onayı verilmedi. Bu rapor yalnızca yerel inceleme içindir."])
    if scan["p0"]:
        lines.append("Önce işaretli dosyalardaki çağrıları ve veri akışını inceleyin.")
    if docs["license"] != "sample_mit":
        lines.append("Kullanım ve dağıtım haklarını hak sahibinden doğrulayın.")
    else:
        lines.append("Lisansın tüm kaynakları kapsadığını ve bildirim koşullarını kontrol edin.")
    if not docs["hardware"]:
        lines.append("Hedef donanımda ölçülmüş bellek kullanımını proje sahibinden isteyin.")
    lines.extend(["", "## Kaynak izleri", "", "- Forge dosya listesi SHA-256: " + scan["digest"]])
    lines.extend(f"- {role} SHA-256: {digest}" for role, digest in sorted(docs["sources"].items()))
    return ("\n".join(lines) + "\n").encode()
