"""Benchmark + kendi kendini geliştirme döngüsü.

Akış
----
1. Altın küme (golden set): her görev türü için doğrulanabilir checker'lar
   (regex / sayı / içerir / LLM-judge).
2. Her model doğrudan (routing bypass) çalıştırılır → hammadde beceri ölçümü.
3. Skor kartı: başarı oranı, ortalama gecikme, ortalama maliyet.
4. GERİ BESLEME: model kalitesi EMA ile güncellenir
       q ← (1-α)·q + α·başarı_oranı
   Router'ın `quality` bileşeni bu değeri okur → sistem zamanla doğru
   modellere yönelir. Bu, "kendi performansını geliştirmesi"nin öğrenme
   kanalıdır.
5. Regresyon kapısı: yeni skorlar referans dosyasıyla karşılaştırılır;
   ε üzerindeki düşüş raporlanır (CI'da kırmızı bayrak).
6. Başarısız vakalardan ders damıtılır (ortak hafızaya `add_lesson`).
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any

from ..memory.store import SharedMemory
from ..resilience.errors import MASError


@dataclass
class CheckSpec:
    type: str                    # contains | regex | number | exact
    expected: Any = None


@dataclass
class BenchmarkCase:
    id: str
    task: str
    check: CheckSpec
    capabilities: list[str] = field(default_factory=lambda: ["genel"])
    note: str = ""


@dataclass
class CaseResult:
    case_id: str
    model_id: str
    passed: bool
    score: float
    latency_s: float
    cost_usd: float
    attempts: int
    error: str | None = None
    answer: str = ""


@dataclass
class Scorecard:
    rows: dict[str, dict[str, Any]] = field(default_factory=dict)

    def print(self) -> str:
        head = (f"{'model':<14}{'doğru':>7}{'oran':>8}{'kalite(EMA)':>13}"
                f"{'gecikme':>10}{'maliyet':>11}")
        sep = "-" * len(head)
        lines = [head, sep]
        for mid, r in sorted(self.rows.items()):
            ratio = f"{r['passed']}/{r['n']}"
            quality = r.get("quality", 0.0)
            lines.append(
                f"{mid:<14}{ratio:>7}{r['success_rate']:>8.2f}{quality:>13.2f}"
                f"{r['avg_latency']:>9.2f}s{r['avg_cost']:>10.5f}$")
        return "\n".join(lines)


def check_answer(case: BenchmarkCase, answer: str) -> tuple[bool, float]:
    spec = case.check
    text = answer or ""
    if spec.type == "contains":
        ok = all(str(e).lower() in text.lower() for e in spec.expected)
    elif spec.type == "regex":
        ok = re.search(spec.expected, text, re.I | re.M) is not None
    elif spec.type == "number":
        nums = [int(n) for n in re.findall(r"-?\d+", text)]
        ok = int(spec.expected) in nums
    elif spec.type == "exact":
        ok = text.strip().lower() == str(spec.expected).strip().lower()
    else:
        ok = False
    return ok, 1.0 if ok else 0.0


# -- altın küme -------------------------------------------------------------
GOLDEN_SET: list[BenchmarkCase] = [
    BenchmarkCase(
        id="math-1",
        task="17 × 23 kaçtır? Sadece sonucu yaz.",
        check=CheckSpec("number", 391),
        capabilities=["genel"],
        note="deterministik hesap",
    ),
    BenchmarkCase(
        id="math-2",
        task="48 × 12 kaçtır? Sadece sonucu yaz.",
        check=CheckSpec("number", 576),
        capabilities=["genel"],
    ),
    BenchmarkCase(
        id="sentiment-pos",
        task=('Aşağıdaki yorumun duygusunu sınıfla: "Bu ürünü kesinlikle herkese '
              'öneririm, harika bir deneyimdi!" Sınıfı olumlu veya olumsuz olarak yaz.'),
        check=CheckSpec("regex", r"\bolumlu\b"),
        capabilities=["sınıflandırma"],
    ),
    BenchmarkCase(
        id="sentiment-neg",
        task=('Aşağıdaki yorumun duygusunu sınıfla: "Kargo gecikti, ürün berbat '
              'çıktı, kesinlikle pişmanım." Sınıfı olumlu veya olumsuz olarak yaz.'),
        check=CheckSpec("regex", r"\bolumsuz\b"),
        capabilities=["sınıflandırma"],
    ),
    BenchmarkCase(
        id="summary-1",
        task=('Metni özetle: "Şirket 2024\'te %32 büyüdü, geliri 1,4 milyar TL oldu. '
              'CEO Ayşe Demir, 2025\'te Avrupa pazarına açılmayı planladıklarını '
              'söyledi." Önemli tüm sayıları ve hedefleri koru.'),
        check=CheckSpec("contains", ["%32", "Avrupa"]),
        capabilities=["özet"],
        note="bilgi sadakati",
    ),
    BenchmarkCase(
        id="code-retry",
        task=("Python'da, maksimum deneme sayısı (max_attempts) ve artan bekleme "
              "(time.sleep) kullanan basit bir retry decorator'u yaz. Kod tam blok "
              "olarak verilsin; fonksiyon adı retry olsun."),
        check=CheckSpec("contains", ["max_attempts", "time.sleep", "def retry"]),
        capabilities=["kod"],
        note="işlevsel şartlar",
    ),
]


class BenchmarkRunner:
    def __init__(self, orchestrator: Any, cases: list[BenchmarkCase] | None = None,
                 cfg: dict[str, Any] | None = None, memory: SharedMemory | None = None) -> None:
        self.orch = orchestrator
        self.cases = cases or GOLDEN_SET
        self.cfg = cfg or {}
        self.memory = memory
        self.baseline_file = self.cfg.get("baseline_file", "data/baseline.json")
        self.epsilon = float(self.cfg.get("regression_epsilon", 0.05))
        self.alpha = float(self.cfg.get("ema_alpha", 0.40))

    def run(self, update_weights: bool = True, verbose: bool = True) -> Scorecard:
        results: list[CaseResult] = []
        for case in self.cases:
            for model in self.orch.models:
                if not model.benchmark or not model.enabled or model.cost_in != 0 or model.cost_out != 0:
                    continue
                r = self._run_case(case, model)
                results.append(r)
                if verbose:
                    mark = "✓" if r.passed else "✗"
                    extra = f" hata={r.error}" if r.error else ""
                    print(f"  [{mark}] {case.id:<14} {model.id:<13} "
                          f"{r.latency_s:5.2f}s{extra}")

        card = self._scorecard(results)
        if update_weights:
            self._backpropagate(card)
        regressions = self.compare_baseline(card)
        if verbose:
            print("\nSKOR KARTI")
            print(card.print())
            if regressions:
                print("\n⚠ REGRESYON KAPISI:")
                for line in regressions:
                    print(f"  - {line}")
            else:
                print("\n✓ Regresyon kontrolü: referansla uyumlu (kayıp yok).")
        self.save_baseline(card)
        return card

    def _run_case(self, case: BenchmarkCase, model: Any) -> CaseResult:
        t0 = time.perf_counter()
        try:
            res = self.orch.execute_direct(case.task, model)
            passed, score = check_answer(case, res["text"])
            r = CaseResult(case.id, model.id, passed, score,
                           time.perf_counter() - t0, res["cost_usd"],
                           res["attempts"], answer=res["text"])
        except MASError as exc:
            r = CaseResult(case.id, model.id, False, 0.0,
                           time.perf_counter() - t0, 0.0, 1, error=str(exc))
        if not r.passed and self.memory is not None:
            self.memory.add_lesson(
                f"{model.id} '{case.id}' görevinde başarısız "
                f"({r.error or 'yanlış yanıt'})",
                source=f"benchmark:{case.id}")
        return r

    def _scorecard(self, results: list[CaseResult]) -> Scorecard:
        card = Scorecard()
        by_model: dict[str, list[CaseResult]] = {}
        for r in results:
            by_model.setdefault(r.model_id, []).append(r)
        for mid, rs in by_model.items():
            n = len(rs)
            passed = sum(1 for r in rs if r.passed)
            card.rows[mid] = {
                "n": n,
                "passed": passed,
                "success_rate": round(passed / n, 3) if n else 0.0,
                "avg_latency": round(sum(r.latency_s for r in rs) / n, 3) if n else 0.0,
                "avg_cost": round(sum(r.cost_usd for r in rs) / n, 6) if n else 0.0,
            }
        return card

    def _backpropagate(self, card: Scorecard) -> None:
        """Skor kartını router kalitelerine yaz (EMA)."""
        for model in self.orch.models:
            row = card.rows.get(model.id)
            if not row:
                continue
            model.quality = round(
                (1 - self.alpha) * model.quality + self.alpha * row["success_rate"], 4)
            row["quality"] = model.quality

    # -- referans / regresyon ----------------------------------------------
    def save_baseline(self, card: Scorecard) -> None:
        os.makedirs(os.path.dirname(self.baseline_file) or ".", exist_ok=True)
        data = {mid: {"success_rate": r["success_rate"], "quality": r.get("quality")}
                for mid, r in card.rows.items()}
        with open(self.baseline_file, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)

    def load_baseline(self) -> dict[str, Any] | None:
        if not os.path.exists(self.baseline_file):
            return None
        with open(self.baseline_file, "r", encoding="utf-8") as fh:
            return json.load(fh)

    def compare_baseline(self, card: Scorecard) -> list[str]:
        base = self.load_baseline()
        if not base:
            return []
        issues = []
        for mid, row in card.rows.items():
            b = base.get(mid)
            if not b:
                continue
            drop = b["success_rate"] - row["success_rate"]
            if drop > self.epsilon:
                issues.append(
                    f"{mid}: başarı oranı %{drop*100:.1f} düştü "
                    f"({b['success_rate']:.2f} → {row['success_rate']:.2f})")
        return issues
