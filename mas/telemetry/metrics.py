"""Telemetri: gecikme, token, maliyet ve hata kayıtları."""
from __future__ import annotations

import json
import time
from collections import defaultdict
from dataclasses import dataclass, asdict
from typing import Any


@dataclass
class CallRecord:
    ts: float
    model_id: str
    task_kind: str
    latency_s: float
    tokens_in: int
    tokens_out: int
    cost_usd: float
    attempts: int
    error: str | None = None


class MetricsLedger:
    """Çağrı bazlı kayıt + model bazlı özet. JSON'a dışa aktarılabilir."""

    def __init__(self) -> None:
        self.records: list[CallRecord] = []
        self._agg: dict[str, dict[str, Any]] = defaultdict(
            lambda: {"calls": 0, "errors": 0, "latency_s": 0.0,
                     "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0}
        )

    def record(self, model_id: str, task_kind: str, latency_s: float,
               tokens_in: int, tokens_out: int, cost_usd: float,
               attempts: int = 1, error: str | None = None) -> None:
        rec = CallRecord(time.time(), model_id, task_kind, latency_s,
                         tokens_in, tokens_out, cost_usd, attempts, error)
        self.records.append(rec)
        a = self._agg[model_id]
        a["calls"] += 1
        a["latency_s"] += latency_s
        a["tokens_in"] += tokens_in
        a["tokens_out"] += tokens_out
        a["cost_usd"] += cost_usd
        if error:
            a["errors"] += 1

    def summary(self) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for mid, a in self._agg.items():
            calls = a["calls"] or 1
            out[mid] = {
                "calls": a["calls"],
                "errors": a["errors"],
                "error_rate": round(a["errors"] / calls, 3),
                "avg_latency_s": round(a["latency_s"] / calls, 3),
                "tokens_in": a["tokens_in"],
                "tokens_out": a["tokens_out"],
                "total_cost_usd": round(a["cost_usd"], 6),
            }
        return out

    def dump(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"summary": self.summary(),
                       "records": [asdict(r) for r in self.records]},
                      fh, ensure_ascii=False, indent=2)
