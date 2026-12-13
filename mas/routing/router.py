"""Model routing: görev → yetkinlik profili → olasılıksal model seçimi.

Skor formülü (her bileşen [0,1] aralığına normalize edilir):

    S(m, t) = w_cap · cap_match + w_qual · quality + w_cost · cost_eff
            + w_lat  · latency_eff + w_health · health

- cap_match : görevin istediği yetkinliklerin modelde karşılanma oranı
- quality   : benchmark EMA'sı (sistem kendi performansını buradan öğrenir)
- cost_eff  : 1 / (1 + birim_maliyet)   → yerel modeller avantajlı
- latency_eff: 1 / (1 + gecikme_saniye)
- health    : devre kesici CLOSED=1.0, HALF_OPEN=0.3, OPEN=0.0 (elenir)

Seçim: softmax(S / T) ile örnekleme + %keşif oranı ile rastgele deneme.
Böylece sistem hem en iyi modele yönelir hem deAlternatifleri güncel tutar.
Bir model hata verirse sıradaki skorlu model yedek zincir olarak devreye girer.
"""
from __future__ import annotations

import math
import random
import re
from dataclasses import dataclass, field

from ..llm.backends import LLMBackend
from ..resilience.errors import BreakerRegistry


# ---------------------------------------------------------------------------
# Görev profili
# ---------------------------------------------------------------------------

CAP_KEYWORDS: dict[str, list[str]] = {
    "kod": ["python", "decorator", "fonksiyon", "sınıf yaz", "kod yaz", "script",
            "regex", "hata ayıklama", "algoritma", "api yaz", "refactor"],
    "özet": ["özetle", "özet ", "kısaca anlat", "summarize", "madde madde"],
    "sınıflandırma": ["sınıfla", "duygu", "sentiment", "etiketle", "kategori",
                      "hangi sınıf", "olumlu", "olumsuz"],
    "analiz": ["analiz", "karşılaştır", "değerlendir", "artıları", "eksileri",
               "faydası", "risk", "yorumla"],
    "yaratıcı": ["hikaye", "şarkı", "reklam metni", "slogan", "yaratıcı",
                 "senaryo", "şiir"],
    "genel": [],
}

MATH_RE = re.compile(r"-?\d+\s*[×*]\s+-?\d+")


@dataclass
class TaskProfile:
    text: str
    capabilities: set[str]
    difficulty: float
    priority: int = 1
    kind: str = "genel"

    def describe(self) -> str:
        return (f"yetenekler={{{', '.join(sorted(self.capabilities))}}} "
                f"tür={self.kind} zorluk={self.difficulty:.2f} öncelik={self.priority}")


class CapabilityClassifier:
    """Anahtar kelime tabanlı, hızlı ve maliyetsiz görev sınıflandırıcı.

    (İsteğe bağlı olarak buraya küçük bir yerel sınıflandırıcı veya LLM
    tabanlı bir 'planner' eklenebilir — arayüz aynı kalır.)
    """

    def classify(self, task: str, priority: int = 1) -> TaskProfile:
        low = " " + task.lower() + " "
        caps: set[str] = set()
        for cap, kws in CAP_KEYWORDS.items():
            if cap == "genel":
                continue
            if any(k in low for k in kws):
                caps.add(cap)
        caps.add("genel")

        kind = max(
            (c for c in caps if c != "genel"),
            key=lambda c: sum(1 for k in CAP_KEYWORDS[c] if k in low),
            default="genel",
        )

        difficulty = 0.25
        if "kod" in caps:
            difficulty += 0.25
        if MATH_RE.search(task):
            difficulty += 0.20
        if len(task) > 300:
            difficulty += 0.15
        if any(k in low for k in ("tasarla", "geliştir", "karşılaştır", "optimiz")):
            difficulty += 0.10
        difficulty = min(1.0, difficulty)

        return TaskProfile(text=task, capabilities=caps,
                           difficulty=difficulty, priority=priority, kind=kind)


# ---------------------------------------------------------------------------
# Model profili
# ---------------------------------------------------------------------------

@dataclass
class ModelProfile:
    id: str
    backend: LLMBackend
    capabilities: set[str]
    cost_in: float = 0.0          # USD / 1k token
    cost_out: float = 0.0         # USD / 1k token
    latency_ms: float = 100.0
    context: int = 8192
    quality: float = 0.5          # benchmark EMA'sı
    enabled: bool = True
    benchmark: bool = True
    tags: set[str] = field(default_factory=set)

    @property
    def unit_cost(self) -> float:
        """Karşılaştırma için hibrit 1k-token maliyeti (girdi:çıktı = 1:1)."""
        return 0.5 * self.cost_in + 0.5 * self.cost_out

    @property
    def latency_s(self) -> float:
        return self.latency_ms / 1000.0

    def est_cost(self, tokens_in: int, tokens_out: int) -> float:
        return (tokens_in / 1000.0) * self.cost_in + (tokens_out / 1000.0) * self.cost_out


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------

class Router:
    def __init__(self, models: list[ModelProfile], cfg: dict,
                 breakers: BreakerRegistry) -> None:
        self.models = models
        self.weights = cfg.get("weights", {})
        self.temperature = float(cfg.get("temperature", 0.35))
        self.exploration = float(cfg.get("exploration", 0.08))
        self.breakers = breakers
        self._rng = random.Random(cfg.get("seed", 42))  # nosec B311 - reproducible routing exploration
        self.last_scores: dict[str, dict[str, float]] = {}

    # -- skor bileşenleri ---------------------------------------------------
    def _components(self, m: ModelProfile, profile: TaskProfile) -> dict[str, float]:
        required = profile.capabilities or {"genel"}
        matched = required & m.capabilities
        cap_match = len(matched) / len(required)
        cost_eff = 1.0 / (1.0 + m.unit_cost)
        latency_eff = 1.0 / (1.0 + m.latency_s)
        state = self.breakers.get(m.id).state
        health = {"closed": 1.0, "half_open": 0.3, "open": 0.0}.get(state, 1.0)
        return {
            "capability": cap_match,
            "quality": m.quality,
            "cost": cost_eff,
            "latency": latency_eff,
            "health": health,
        }

    def score(self, m: ModelProfile, profile: TaskProfile) -> float:
        comps = self._components(m, profile)
        w = self.weights
        return sum(w.get(k, 0.0) * v for k, v in comps.items())

    # -- aday zinciri -------------------------------------------------------
    def candidates(self, profile: TaskProfile, k: int = 3) -> list[ModelProfile]:
        """Birincil model + yedek zincir. OPEN olan modeller elenir."""
        alive = [m for m in self.models if m.enabled and m.cost_in == 0 and m.cost_out == 0
                 and profile.capabilities <= m.capabilities
                 and self.breakers.get(m.id).is_available]
        if not alive:
            return []

        scored: list[tuple[float, ModelProfile]] = []
        for m in alive:
            s = self.score(m, profile)
            self.last_scores[m.id] = self._components(m, profile)
            self.last_scores[m.id]["total"] = s
            scored.append((s, m))
        scored.sort(key=lambda x: -x[0])

        # keşif: %olasılıkla rastgele bir modeli birincil yap
        if self._rng.random() < self.exploration and len(scored) > 1:
            pick = self._rng.choice(scored[: min(3, len(scored))])
            primary = pick[1]
        elif self.temperature <= 0:
            primary = scored[0][1]
        else:
            # softmax örnekleme (T küçük → neredeyse greedy)
            temps = [s / max(self.temperature, 1e-6) for s, _ in scored]
            mx = max(temps)
            exps = [math.exp(t - mx) for t in temps]
            total = sum(exps)
            r = self._rng.random() * total
            acc = 0.0
            primary = scored[-1][1]
            for (s, m), e in zip(scored, exps):
                acc += e
                if r <= acc:
                    primary = m
                    break

        chain = [primary] + [m for _, m in scored if m.id != primary.id]
        return chain[: max(1, k)]

    def explain(self, profile: TaskProfile, n: int = 3) -> list[str]:
        lines = []
        for m in self.models:
            if not m.enabled:
                continue
            c = self._components(m, profile)
            s = sum(self.weights.get(k, 0.0) * v for k, v in c.items())
            state = self.breakers.get(m.id).state
            lines.append(
                f"  {m.id:<14} skor={s:.3f} "
                f"[cap={c['capability']:.2f} qual={c['quality']:.2f} "
                f"cost={c['cost']:.2f} lat={c['latency']:.2f} hlth={c['health']:.2f}] "
                f"devre={state}"
            )
        lines.sort(key=lambda ln: -float(ln.split("skor=")[1].split()[0]))
        return lines[:n]
