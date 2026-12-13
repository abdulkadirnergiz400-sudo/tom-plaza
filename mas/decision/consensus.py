"""Karar mekanizması — aday yanıtları karşılaştırır, anlaşmazlığı çözer.

Stratejiler
-----------
1. gate    : Tek aday. Güven eşiğinin üstündeyse kabul; altındaysa
             sistem otomatik olarak ESKALASYON ister (daha fazla model
             çağrılır ve karar ensemble'a dönüştürülür).
2. single  : Açıkça tek model istendiğinde (hız öncelikli görevler).
3. ensemble: Adaylar normalize edilip kümelere ayrılır (kendiliğinden
             tutarlılık / self-consistency), kümelere ağırlıklı oy verilir:
                 w = 0.4·güven + 0.4·benchmark_kalitesi + 0.2·yönlendirme_skoru
4. judge   : Oylama eşiği (anlaşma oranı < 0.75) tutmazsa tarafsız bir
             hakem modeline adaylar sunulur; "KAZANAN: <harf>" yanıtı
             parse edilir. Hakem başarısız olursa ağırlıklı oya düşer.

Çıkarım: çoğunluk her zaman doğru değil — ağırlıklar kalite ve güvene
göre ayarlandığı için "az ama güçlü" model bloğu çoğunluğu yenebilir.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

from ..routing.router import TaskProfile

_META_STOP = {"ve", "veya", "bir", "bu", "şu", "için", "çünkü", "ile", "da", "de",
              "mi", "olarak", "yani", "cevap", "sınıf", "sınıfı", "duygu",
              "durum", "yanıt", "doğru", "lütfen", "yaz", "the", "a", "is"}


@dataclass
class Candidate:
    model_id: str
    text: str
    confidence: float
    quality: float
    route_score: float
    latency_s: float
    cost_usd: float
    attempts: int = 1

    @property
    def weight(self) -> float:
        return 0.4 * self.confidence + 0.4 * self.quality + 0.2 * self.route_score


@dataclass
class Decision:
    final_text: str
    strategy: str
    confidence: float
    agreement: float
    rationale: str
    used_models: list[str] = field(default_factory=list)
    escalate: bool = False


def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-zçğıöşü0-9%]+", text.lower())
            if w not in _META_STOP and len(w) > 1}


def _sim(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    if not inter:
        return 0.0
    return max(inter / len(ta | tb), inter / min(len(ta), len(tb)))


class DecisionEngine:
    def __init__(self, cfg: dict) -> None:
        self.threshold = float(cfg.get("confidence_threshold", 0.78))
        self.mode = cfg.get("decision", "auto")
        self.max_ensemble = int(cfg.get("max_ensemble", 3))
        self.judge_model_id = cfg.get("judge")

    # -- planlama -----------------------------------------------------------
    def plan(self, profile: TaskProfile) -> tuple[str, int]:
        """Görev kaç adayla çalışılacak? (çalıştırma öncesi)"""
        if self.mode == "single":
            return "single", 1
        if self.mode == "ensemble":
            return "ensemble", self.max_ensemble
        if profile.priority >= 2 or profile.difficulty >= 0.65:
            return "ensemble", self.max_ensemble
        return "gate", 1

    # -- karar --------------------------------------------------------------
    def decide(self, profile: TaskProfile, candidates: list[Candidate],
               strategy: str,
               judge_fn: Callable[[TaskProfile, list[Candidate]], tuple[int, str] | None] | None = None,
               ) -> Decision:
        if not candidates:
            raise ValueError("aday yok")

        # Tek aday yolları
        if strategy in ("gate", "single"):
            best = max(candidates, key=lambda c: c.weight)
            if strategy == "gate" and best.confidence < self.threshold:
                return Decision(
                    final_text=best.text, strategy="escalate",
                    confidence=best.confidence, agreement=1.0,
                    rationale=(f"güven {best.confidence:.2f} < eşik "
                               f"{self.threshold:.2f} → daha fazla model iste"),
                    used_models=[best.model_id], escalate=True)
            return Decision(
                final_text=best.text, strategy=strategy,
                confidence=best.confidence, agreement=1.0,
                rationale="tek aday, güven eşiği sağlandı",
                used_models=[best.model_id])

        # Ensemble: kümelenme + ağırlıklı oy
        clusters: list[list[Candidate]] = []
        for c in candidates:
            for cl in clusters:
                if _sim(c.text, cl[0].text) >= 0.5:
                    cl.append(c)
                    break
            else:
                clusters.append([c])

        total_w = sum(c.weight for c in candidates) or 1.0
        ranked = sorted(
            clusters,
            key=lambda cl: -sum(c.weight for c in cl),
        )
        top = ranked[0]
        top_w = sum(c.weight for c in top)
        share = top_w / total_w
        second_w = sum(c.weight for c in ranked[1]) if len(ranked) > 1 else 0.0
        margin = (top_w - second_w) / total_w
        winner = max(top, key=lambda c: c.weight)
        used = [c.model_id for c in candidates]

        # Hakem yolu: anlaşma düşükse
        if len(ranked) > 1 and share < 0.75 and judge_fn is not None:
            verdict = judge_fn(profile, candidates)
            if verdict is not None:
                idx, rationale = verdict
                chosen = candidates[idx]
                return Decision(
                    final_text=chosen.text, strategy="judge",
                    confidence=0.85, agreement=round(share, 2),
                    rationale=f"hakem kararı — {rationale}",
                    used_models=used)

        return Decision(
            final_text=winner.text, strategy="ensemble",
            confidence=round(min(0.97, share + 0.1), 2),
            agreement=round(share, 2),
            rationale=(f"{len(candidates)} aday, {len(ranked)} küme; "
                       f"zafer payı %{share*100:.0f}, marj %{margin*100:.0f}"),
            used_models=used)
