"""Ortak hafıza (shared memory) — üç katmanlı siyah tahta modeli.

1. WorkingMemory  : son etkileşimler, karakter bütçeli kaydırıcı pencere.
                     Her görevde modele bağlam olarak enjekte edilir.
2. EpisodicStore  : SQLite geçmiş görev kayıtları (görev, karar, modeller,
                     skor, hata, maliyet). Benzer geçmiş görevler geri çağırılır.
3. LessonStore    : çıkarılan "dersler" — hatalardan ve benchmark
                     regresyonlarından damıtılan bilgiler. Tekrarlanan
                     hatalarda destek (support) artar, kalıcı öğrenmeye dönüşür.

Geri çağırma (recall): sorgu ile dersler/geçmiş görevler arasındaki
kelime kesişim benzerliği — sıfır bağımlılık, yerel, ücretsiz.
"""
from __future__ import annotations

import os
import re
import sqlite3
import time
from collections import deque
from typing import Any

_STOP = {"ve", "veya", "bir", "bu", "şu", "için", "çünkü", "ile", "da", "de",
         "mi", "mu", "olarak", "yani", "the", "a", "is", "of", "to"}


def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-zçğıöşü0-9]+", text.lower())
            if w not in _STOP and len(w) > 1}


def _sim(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    if not inter:
        return 0.0
    return inter / min(len(a), len(b))  # containment benzerliği


class SharedMemory:
    def __init__(self, cfg: dict[str, Any]) -> None:
        self.working: deque[dict[str, Any]] = deque(maxlen=40)
        self.working_char_budget = int(cfg.get("working_char_budget", 2400))
        self.recall_top_k = int(cfg.get("recall_top_k", 4))
        self.sim_threshold = float(cfg.get("similarity_threshold", 0.30))
        self.db_path = cfg.get("episodic_db", "data/episodes.db")
        os.makedirs(os.path.dirname(self.db_path) or ".", exist_ok=True)
        self._db = sqlite3.connect(self.db_path, check_same_thread=False)
        self._db.execute(
            """CREATE TABLE IF NOT EXISTS episodes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL, task TEXT, kind TEXT, strategy TEXT,
                models TEXT, agreement REAL, cost_usd REAL,
                latency_s REAL, errors TEXT, answer TEXT)"""
        )
        self._db.execute(
            """CREATE TABLE IF NOT EXISTS lessons (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL, text TEXT, source TEXT, support INTEGER)"""
        )
        self._db.commit()

    def close(self):
        self._db.close()

    # -- çalışan bellek -----------------------------------------------------
    def push(self, role: str, content: str) -> None:
        self.working.append({"role": role, "content": content, "ts": time.time()})

    def working_context(self, max_chars: int | None = None) -> str:
        budget = max_chars or self.working_char_budget
        parts: list[str] = []
        used = 0
        for item in reversed(self.working):
            line = f"[{item['role']}] {item['content'][:400]}"
            if used + len(line) > budget:
                break
            parts.append(line)
            used += len(line)
        return "\n".join(reversed(parts)) or "(boş)"

    # -- episodik -----------------------------------------------------------
    def add_episode(self, task: str, kind: str, strategy: str, models: list[str],
                    agreement: float, cost_usd: float, latency_s: float,
                    errors: list[str], answer: str) -> int:
        cur = self._db.execute(
            "INSERT INTO episodes (ts, task, kind, strategy, models, agreement,"
            " cost_usd, latency_s, errors, answer) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (time.time(), task, kind, strategy, ",".join(models), agreement,
             cost_usd, latency_s, " | ".join(errors), answer[:2000]),
        )
        self._db.commit()
        return int(cur.lastrowid)

    def similar_episodes(self, query: str, k: int | None = None) -> list[dict[str, Any]]:
        k = k or self.recall_top_k
        q = _tokens(query)
        rows = self._db.execute(
            "SELECT task, kind, strategy, models, agreement, answer "
            "FROM episodes ORDER BY id DESC LIMIT 200").fetchall()
        scored = []
        for r in rows:
            # görev metnine ek olarak tür/yanıt da eşleşmeye dahil edilir
            s = max(_sim(q, _tokens(r[0])),
                    _sim(q, _tokens(f"{r[0]} {r[1]} {r[5][:200]}")))
            if s >= self.sim_threshold:
                scored.append((s, r))
        scored.sort(key=lambda x: -x[0])
        seen: set[str] = set()
        out: list[dict[str, Any]] = []
        for _, r in scored:
            if r[0] in seen:  # aynı görev tekrar koşulmuşsa tekilsin
                continue
            seen.add(r[0])
            out.append({"task": r[0], "kind": r[1], "strategy": r[2],
                        "models": r[3], "agreement": r[4], "answer": r[5]})
            if len(out) >= k:
                break
        return out

    # -- dersler ------------------------------------------------------------
    def add_lesson(self, text: str, source: str) -> None:
        """Benzer ders zaten varsa destek sayısını artırır (kalıcı öğrenme)."""
        t = _tokens(text)
        rows = self._db.execute("SELECT id, text, support FROM lessons").fetchall()
        for lid, ltext, support in rows:
            if _sim(t, _tokens(ltext)) >= 0.6:
                self._db.execute(
                    "UPDATE lessons SET support = ?, text = ? WHERE id = ?",
                    (support + 1, text if support + 1 > support else ltext, lid))
                self._db.commit()
                return
        self._db.execute(
            "INSERT INTO lessons (ts, text, source, support) VALUES (?,?,?,1)",
            (time.time(), text, source))
        self._db.commit()

    def recall_lessons(self, query: str, k: int | None = None) -> list[dict[str, Any]]:
        k = k or self.recall_top_k
        q = _tokens(query)
        rows = self._db.execute("SELECT text, source, support FROM lessons").fetchall()
        scored = sorted(
            ((_sim(q, _tokens(r[0])), r) for r in rows),
            key=lambda x: (-x[0], -x[1][2]),
        )
        return [{"text": r[0], "source": r[1], "support": r[2], "sim": round(s, 2)}
                for s, r in scored[:k] if s >= self.sim_threshold]

    def recall(self, query: str, k: int | None = None) -> str:
        """Model bağlamı için birleşik geri çağırma bloğu."""
        lessons = self.recall_lessons(query, k)
        eps = self.similar_episodes(query, k)
        blocks: list[str] = []
        if lessons:
            blocks.append("Geçmiş dersler:\n" + "\n".join(
                f"- ({l['support']}x) {l['text']}" for l in lessons))
        if eps:
            blocks.append("Benzer geçmiş görevler:\n" + "\n".join(
                f"- [{e['strategy']}] {e['task'][:100]} → {e['answer'][:120]}"
                for e in eps))
        return "\n".join(blocks) or "(ilgili geçmiş yok)"

    def stats(self) -> dict[str, Any]:
        n_ep = self._db.execute("SELECT COUNT(*) FROM episodes").fetchone()[0]
        n_ls = self._db.execute("SELECT COUNT(*) FROM lessons").fetchone()[0]
        return {"episodes": n_ep, "lessons": n_ls, "working_items": len(self.working)}
