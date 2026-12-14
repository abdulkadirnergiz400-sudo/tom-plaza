"""Fixed local demo. No document path, command or network options."""
import sys

from . import doctor
from .approval import ApprovalGate, principal, display_notice as say
from .academy_review import _read, _workspace, assess, scope
from .models import TaskStatus
from mas.artifacts.store import _check_path

SAMPLES = {
    "plan.md": "# Deneme\nYetenek: Metin arama\nYetenek: Çevrimdışı çalışma\nLisans: MIT\n",
    "checks.txt": "Deneme verileri\nRisk: Kişisel veri\n",
}


def prepare():
    folder = _workspace(doctor.workspace())
    inbox = _check_path(folder / "inbox" / "demo")
    inbox.mkdir(parents=True, exist_ok=True)
    expected = {name: value.encode() for name, value in SAMPLES.items()}
    names = {item.name for item in inbox.iterdir()}
    if not names <= expected.keys():
        raise ValueError
    existing = _read(inbox) if names else {}
    if not existing.items() <= expected.items():
        raise ValueError
    for name, content in expected.items():
        if name not in existing:
            with (inbox / name).open("xb") as stream:
                stream.write(content)
    if _read(inbox) != expected:
        raise ValueError
    return folder


def main():
    if sys.argv[1:] in (["--help"], ["-h"]):
        say("tom-review: iki sentetik belgeyi yerel incele ve onayla teslim et.")
        return 0
    if len(sys.argv) != 1 or not sys.stdin.isatty() or not sys.stdout.isatty():
        say("Parametresiz, etkileşimli terminal gerekli.")
        return 2
    try:
        if not doctor.check():
            return 1
        folder = prepare()
        gate = ApprovalGate({(*scope("demo"), "deliver"): {principal()}})
        say("Yerel örnek. Teslim için APPROVE ve ekrandaki kodu yazın.")
        state, target = assess(folder, "demo", gate=gate)
        if state != TaskStatus.SUCCEEDED:
            say("Teslim onaylanmadı.")
            return 1
        for name in ("rapor.md", "manifest.json"):
            say(str((target / name).relative_to(doctor.ROOT)))
        return 0
    except (Exception, KeyboardInterrupt):
        say("Teslim tamamlanamadı. Onayı, izinleri ve özel demo klasörünü kontrol edin.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
