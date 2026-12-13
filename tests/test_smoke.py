#!/usr/bin/env python3
"""Hızlı duman testleri: python tests/test_smoke.py"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mas.decision.consensus import Candidate, DecisionEngine
from mas.memory.store import SharedMemory
from mas.orchestration.orchestrator import Orchestrator
from mas.resilience.errors import BreakerRegistry, CircuitBreaker, RetryPolicy, TransientError
from mas.routing.router import TaskProfile


def test_circuit_breaker() -> None:
    b = CircuitBreaker(failure_threshold=2, reset_timeout=0.01)
    assert b.allow()
    b.on_failure()
    b.on_failure()
    assert b.state == "open"
    assert not b.allow()
    import time
    time.sleep(0.02)
    assert b.allow()  # half_open
    b.on_success()
    assert b.state == "closed"


def test_retry_policy() -> None:
    calls = {"n": 0}

    def flaky() -> str:
        calls["n"] += 1
        if calls["n"] < 2:
            raise TransientError("birinci sefer")
        return "ok"

    out = RetryPolicy(max_attempts=3, base_delay=0.01, max_delay=0.02).run(flaky)
    assert out == "ok" and calls["n"] == 2


def test_decision_gate_escalates() -> None:
    eng = DecisionEngine({"confidence_threshold": 0.78, "decision": "auto"})
    profile = TaskProfile(text="x", capabilities={"genel"}, difficulty=0.3)
    low = Candidate("m1", "yanıt", 0.5, 0.5, 0.5, 0.1, 0.0)
    dec = eng.decide(profile, [low], "gate")
    assert dec.escalate


def test_memory_roundtrip() -> None:
    mem = SharedMemory({"episodic_db": "data/test_episodes.db",
                        "similarity_threshold": 0.3})
    mem.add_lesson("local-7b kod görevlerinde başarısız", source="test")
    mem.add_episode("17 × 23 kaçtır?", "genel", "single", ["local-14b"],
                    1.0, 0.0, 0.2, [], "391")
    out = mem.recall("kod görevi hata")
    assert "local-7b" in out, out
    assert "Geçmiş dersler" in out, out


def test_end_to_end() -> None:
    orch = Orchestrator("config.yaml")
    res = orch.handle("17 × 23 kaçtır? Sadece sonucu yaz.")
    assert res.final_text.strip()
    assert res.decision.strategy in {"gate", "single", "ensemble", "judge"}
    assert res.episode_id is not None
    # benchmark hızlı koşu (birkaç vaka)
    from mas.evaluation.benchmark import GOLDEN_SET, BenchmarkRunner
    runner = BenchmarkRunner(orch, cases=GOLDEN_SET[:2],
                             cfg={**orch.cfg.get("benchmark", {}),
                                  "baseline_file": "data/test_baseline.json"})
    card = runner.run(update_weights=True, verbose=False)
    assert set(card.rows) >= {"local-14b"}
    assert card.rows["local-14b"]["success_rate"] >= card.rows["local-tiny"]["success_rate"]


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"  ✓ {fn.__name__}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"  ✗ {fn.__name__}: {type(exc).__name__}: {exc}")
    print(f"\n{len(fns) - failed}/{len(fns)} test geçti")
    sys.exit(1 if failed else 0)
