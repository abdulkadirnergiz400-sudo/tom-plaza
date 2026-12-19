"""Deterministic, non-executing department plan previews.

This module intentionally creates no tasks, makes no network calls and grants no
approval. It is the first, read-only slice of the General Directorate MVP.
"""
from dataclasses import dataclass
from typing import Tuple

from . import github_source, submission


@dataclass(frozen=True)
class Capability:
    key: str
    title: str
    implemented: bool
    effect: str


CAPABILITIES = (
    Capability("academy", "Academy", True, "Yerel TXT/MD belgeleri okur"),
    Capability("scout", "Scout", True, "Yalnız onaydan sonra public GitHub GET"),
    Capability("forge", "Forge", True, "Statik tarama; bağımsız yürütücü değil"),
    Capability("commerce", "E-ticaret", False, "Planlandı; yürütme yok"),
    Capability("media", "İçerik", False, "Planlandı; yürütme yok"),
)


@dataclass(frozen=True)
class Step:
    department: str
    action: str
    permission: str


@dataclass(frozen=True)
class Preview:
    template: str
    source: str
    steps: Tuple[Step, ...]
    saved: bool = False


def preview(template: str, source: str) -> Preview:
    """Validate the source and display existing pipeline steps, without side effects."""
    if template == "Yerel belge inceleme":
        submission.project_key(source)
        steps = (
            Step("Academy", "Belge kaydı ve dizinleme", "Yerel belge okuma"),
            Step("Forge", "Statik tarama", "Yerel inceleme"),
            Step("Academy", "Rapor ve doğrulama", "Yerel çıktı"),
            Step("Teslim", "Raporu kaydet", "Terminalde ayrı kullanıcı onayı"),
        )
    elif template == "Public GitHub inceleme":
        github_source.repository(source)
        steps = (
            Step("Scout", "Depo metadata", "Terminalde ağ onayı 1"),
            Step("Scout", "Sabit commit dosyaları", "Terminalde ağ onayı 2"),
            Step("Forge", "Statik tarama", "Kaynak kodu çalıştırılmaz"),
            Step("Scout", "Rapor ve doğrulama", "Yerel çıktı"),
            Step("Teslim", "Raporu kaydet", "Terminalde ayrı kullanıcı onayı 3"),
        )
    else:
        raise ValueError("Bilinmeyen görev şablonu")
    return Preview(template, source, steps)
