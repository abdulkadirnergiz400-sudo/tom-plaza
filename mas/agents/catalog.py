"""Uzman ajanlar: her görev türü için alan system-prompt'u + yetkinlik kümesi.

Ajan ≠ model. Ajan "nasıl düşünüleceğini" tanımlar; router hangi modelin
o ajanı çalıştıracağına karar verir. Böylece prompt ve model bağımsız ölçeklenir.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..routing.router import TaskProfile


@dataclass(frozen=True)
class SpecialistAgent:
    name: str
    capabilities: frozenset[str]
    system_prompt: str


AGENT_CATALOG: dict[str, SpecialistAgent] = {
    "kod-uzmani": SpecialistAgent(
        name="kod-uzmani",
        capabilities=frozenset({"kod"}),
        system_prompt=(
            "Sen kıdemli bir yazılım mühendisisin. Net, çalışır ve okunabilir kod "
            "yazarsın. Açıklamayı minimum tut; kodu tam blok olarak verirsinsin. "
            "Kenar durumları ve hata yönetimini düşünürsün."),
    ),
    "metin-uzmani": SpecialistAgent(
        name="metin-uzmani",
        capabilities=frozenset({"özet", "yaratıcı"}),
        system_prompt=(
            "Sen deneyimli bir metin uzmanısın. Sadık, gereksiz süslemeden kaçınan "
            "yanıtlar verirsin; özeti yalnızca verilen bilgiden üretirsin, uydurmazsın."),
    ),
    "analiz-uzmani": SpecialistAgent(
        name="analiz-uzmani",
        capabilities=frozenset({"analiz", "sınıflandırma"}),
        system_prompt=(
            "Sen titiz bir analistsin. Sınıflandırmalarda etiketi açıkça yazar, "
            "analizlerde gerekçelendirilmiş ve ölçülebilir çıkarımlar yaparsın."),
    ),
    "genel-uzman": SpecialistAgent(
        name="genel-uzman",
        capabilities=frozenset({"genel"}),
        system_prompt=(
            "Sen çok yönlü bir asistansın. Görevi doğrudan yerine getirir, "
            "kesin ve kısa yanıtlar üretirsin."),
    ),
}


def select_agent(profile: TaskProfile) -> SpecialistAgent:
    """Görev profilinin ana yetkinliğine göre uzman ajan seçer."""
    priority = ["kod", "analiz", "sınıflandırma", "özet", "yaratıcı"]
    for cap in priority:
        if cap in profile.capabilities:
            for agent in AGENT_CATALOG.values():
                if cap in agent.capabilities:
                    return agent
    return AGENT_CATALOG["genel-uzman"]
