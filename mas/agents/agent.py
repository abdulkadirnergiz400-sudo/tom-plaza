"""Ajan yürütme yardımcıları: prompt üretimi ve çıktı doğrulama."""
from __future__ import annotations

import re

from ..resilience.errors import OutputError
from ..routing.router import TaskProfile
from .catalog import AGENT_CATALOG, SpecialistAgent, select_agent  # noqa: F401


def build_messages(agent: SpecialistAgent, profile: TaskProfile, context: str) -> list[dict[str, str]]:
    user = (
        f"GÖREV:\n{profile.text}\n\n"
        f"BAĞLAM (ortak hafızadan):\n{context}\n\n"
        "KURALLAR: Yanıtını doğrudan ver; gereksiz giriş/kapanış cümlesi yazma."
    )
    return [
        {"role": "system", "content": agent.system_prompt},
        {"role": "user", "content": user},
    ]


class OutputValidator:
    """Görev tipine göre çıktı şartları; sağlanmazsa OutputError fırlatır
    → RetryPolicy aynı modeli yeniden dener, yetmezse yedek zincire geçilir."""

    def validate(self, profile: TaskProfile, text: str) -> str:
        t = (text or "").strip()
        if not t:
            raise OutputError("çıktı çok kısa")
        if re.search(r"[×*]\s*\d", profile.text) and not re.search(r"\d", t):
            raise OutputError("sayısal sonuç yok")
        low = profile.text.lower()
        if "decorator" in low and "python" in low and "def " not in t:
            raise OutputError("kod bloğu bulunamadı")
        if ("olumlu" in low or "olumsuz" in low) and not re.search(
                r"\bolumlu\b|\bolumsuz\b", t):
            raise OutputError("sınıflandırma etiketi yok")
        match = re.fullmatch(r"\s*(-?\d+)\s*[×*]\s*(-?\d+)\s*(?:kaçtır\??)?\s*(?:Sadece sonucu yaz\.?)?\s*", profile.text, re.I)
        if match and t != str(int(match[1]) * int(match[2])):
            raise OutputError("çarpım sonucu yanlış")
        return t
