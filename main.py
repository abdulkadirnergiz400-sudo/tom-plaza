#!/usr/bin/env python3
"""MAS demo uçtan uca çalıştırıcı.

Bölümler:
  1) Gerçek görevlerin orkestratörden geçirilmesi (routing, yedekleme, karar)
  2) Benchmark + geri besleme (model kalitesi güncellenir)
  3) İyileşme sonrası yönlendirme karşılaştırması
  4) Ortak hafıza geri çağırımı + sistem raporu
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mas.orchestration.orchestrator import Orchestrator

TASKS: list[tuple[str, int]] = [
    (
        "Metni özetle: \"Şirket 2024'te %32 büyüdü, geliri 1,4 milyar TL oldu. "
        "CEO Ayşe Demir, 2025'te Avrupa pazarına açılmayı planladıklarını söyledi.\" "
        "Önemli tüm sayıları ve hedefleri koru.",
        1,
    ),
    (
        "Aşağıdaki yorumun duygusunu sınıfla: \"Bu ürünü kesinlikle herkese "
        "öneririm, harika bir deneyimdi!\" Sınıfı olumlu veya olumsuz olarak yaz.",
        1,
    ),
    (
        "17 × 23 kaçtır? Sadece sonucu yaz.",
        1,
    ),
    (
        "Öncelikli görev: Aşağıdaki müşteri yorumunun duygusunu sınıfla: "
        "\"Kargo gecikti, ürün berbat çıktı, kesinlikle pişmanım.\" "
        "Sınıfı olumlu veya olumsuz olarak yaz.",
        2,
    ),
    (
        "Python'da, maksimum deneme sayısı (max_attempts) ve artan bekleme "
        "(time.sleep) kullanan basit bir retry decorator'u yaz. Kod tam blok "
        "olarak verilsin; fonksiyon adı retry olsun.",
        2,
    ),
]


def banner(title: str) -> None:
    print("\n" + "=" * 66)
    print(f"  {title}")
    print("=" * 66)


def main() -> None:
    orch = Orchestrator("config.yaml")
    banner(f"{orch.cfg.get('system', {}).get('name', 'MAS')} — çoklu ajanlı yerel sistem")

    print("Kayıtlı modeller:")
    for m in orch.models:
        caps = ", ".join(sorted(m.capabilities))
        print(f"  {m.id:<14} yetkinlik=[{caps}] maliyet={m.unit_cost:.3f} $/1k "
              f"gecikme={m.latency_ms:.0f}ms")

    # Bölüm 1: görevler
    banner("BÖLÜM 1 — Görev işleme (routing → yürütme → karar → hafıza)")
    for idx, (task, prio) in enumerate(TASKS, 1):
        print(f"\n[{idx}] Görev (öncelik={prio}): {task[:90]}...")
        res = orch.handle(task, priority=prio)
        for line in res.trace:
            print(f"  {line}")
        res.show()

    # Bölüm 2: benchmark
    banner("BÖLÜM 2 — Benchmark: uzmanlık ölçümü ve geri besleme")
    print("Altın küme her modelin UZMANLIK SEVİYESİNİ doğrudan ölçer "
          "(routing bypass):\n")
    orch.benchmark(verbose=True)

    # Bölüm 3: iyileşme sonrası yönlendirme
    banner("BÖLÜM 3 — Öğrenme sonrası yönlendirme (başlangıç kalitesi → bugün)")
    from mas.routing.router import TaskProfile
    probe = orch.classifier.classify("17 × 23 kaçtır?")
    print("Örnek görev profilinde güncel skorlar:")
    for line in orch.router.explain(probe, n=5):
        print(line)
    print("\nNot: başlangıçta tüm kalite değerleri 0.50 idi; benchmark sonrası "
          "zayıf modeller geriye, güçlü modeller öne çekildi.")

    # Bölüm 4: hafıza + rapor
    banner("BÖLÜM 4 — Ortak hafıza ve sistem raporu")
    print("Sorgu: 'retry kod hata' → geri çağırma:")
    print(orch.memory.recall("retry kod hata"))
    print("\nSorgu: 'duygu sentiment sınıflandırma' → geri çağırma:")
    print(orch.memory.recall("duygu sentiment sınıflandırma"))
    orch.report()
    print("\n✓ Demo tamamlandı. Gerçek modeller için config.yaml'daki backend: "
          "ollama / openai_compat seçeneklerini kullanın.")


if __name__ == "__main__":
    main()
