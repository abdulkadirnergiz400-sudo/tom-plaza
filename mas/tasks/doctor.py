"""Offline preflight. Only explicit flags may contact the local adapter."""
import argparse
from contextlib import closing
from importlib import metadata
from pathlib import Path
import re
import shutil
import sqlite3
import sys
import tempfile
import time

from mas.artifacts.store import _check_path
from . import ollama
from .approval import display_notice as say

ROOT = Path(__file__).absolute().parents[2]
WORK = ".tom-review/first-use"


def workspace():
    if Path.cwd() != ROOT or not _check_path(ROOT / "requirements.txt").is_file():
        raise ValueError
    folder = _check_path(ROOT / WORK)
    _check_path(folder / "data" / "tom_core.db")
    return folder


def packages():
    for name in ("PyYAML", "pypdf"):
        version = metadata.version(name)
        if name == "pypdf" and version != "6.21.4":
            return False
        if name == "PyYAML" and not re.fullmatch(r"(?:[6-9]|[1-9]\d+)(?:\.\d+)+", version):
            return False
    return True


def probe(folder):
    # Never open an existing user database. Test a real commit on the same volume.
    parent = folder / "data"
    while not parent.exists():
        parent = parent.parent
    if shutil.disk_usage(parent).free < 32 * 1024**2:
        raise OSError
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        with closing(sqlite3.connect(Path(tmp) / "probe.db")) as db, db:
            db.execute("PRAGMA temp_store=MEMORY")
            db.execute("CREATE TABLE probe (id INTEGER)")
            db.execute("INSERT INTO probe VALUES (1)")


def check():
    say("FFmpeg / TTS: kapsam dışı.")
    say("Sanal ortam: " + ("etkin" if sys.prefix != sys.base_prefix else "algılanmadı"))
    if sys.version_info < (3, 10):
        say("Python 3.10 veya üstü gerekli.")
        return False
    say(f"Python {sys.version_info.major}.{sys.version_info.minor}: uygun.")
    try:
        folder = workspace()
    except Exception:
        say("Proje kökü veya çalışma dizini geçersiz. Bağlantıları kontrol edin.")
        return False
    try:
        if not packages():
            raise ValueError
    except Exception:
        say("PyYAML veya pypdf eksik veya uyumsuz. requirements.txt dosyasını kontrol edin.")
        return False
    try:
        probe(folder)
    except Exception:
        say("Yazma / SQLite denemesi başarısız. İzinleri ve en az 32 MiB boş alanı kontrol edin.")
        return False
    say("Proje kökü, paketler, çalışma alanı ve geçici SQLite yazımı uygun.")
    return True


def tags():
    data = ollama._http("127.0.0.1", "/api/tags", None, time.monotonic() + 5)
    if not isinstance(data.get("models"), list):
        raise ValueError
    names = set()
    for tag in data["models"]:
        try:
            name = ollama.allowed(tag.get("name"))
        except ValueError:
            continue
        if ("remote_host" not in tag and "remote_model" not in tag
                and tag.get("model", name) == name
                and re.fullmatch("[0-9a-f]{64}", tag.get("digest", ""))):
            names.add(name)
    say("Ollama servisi erişilebilir. İzinli yerel modeller: " + (", ".join(sorted(names)) or "yok"))


def smoke(model):
    ollama.allowed(model)
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError
    say(f"{model} için tek yerel deneme. Yalnız sabit seçenekler gönderilir.")
    if input("Onay icin ONAY yazin: ") != "ONAY":
        raise PermissionError
    start = time.monotonic()
    receipt = ollama.suggest(model, {}, {"license": "sample_mit", "hardware": True})
    say(f"{model} | 1 deneme | toplam {time.monotonic() - start:.2f} sn")
    if receipt["mode"] != "local_suggestion":
        raise ValueError
    say("Model çalıştı. Yapılandırılmış yanıt doğrulandı.")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tom-doctor", allow_abbrev=False,
                                     description="Yerel kurulum denetimi")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check-ollama", action="store_true", help="Yerel model listesini sorgula")
    group.add_argument("--smoke-ollama", metavar="MODEL", help="Onayla tek model denemesi yap")
    args, unknown = parser.parse_known_args(argv)
    if unknown:
        return 2
    if not check():
        say("Model çalışması doğrulanmadı.")
        return 1
    try:
        if args.smoke_ollama is not None:
            smoke(args.smoke_ollama)
            return 0
        if args.check_ollama:
            tags()
        say("Model çalışması doğrulanmadı.")
        return 0
    except (Exception, KeyboardInterrupt):
        say("Ollama denetimi tamamlanamadı veya iptal edildi. Model çalışması doğrulanmadı.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
