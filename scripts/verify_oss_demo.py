"""Offline smoke demo; run from a reviewed, trusted checkout."""
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from mas.orchestration.orchestrator import Orchestrator

def main():
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    if not cfg.get("models") or any(m.get("backend") != "mock" for m in cfg["models"]):
        raise RuntimeError("Verification requires explicit mock-only backends")
    with tempfile.TemporaryDirectory() as tmp:
        cfg.setdefault("memory", {})["episodic_db"] = str(Path(tmp) / "episodes.db")
        cfg.setdefault("benchmark", {})["baseline_file"] = str(Path(tmp) / "baseline.json")
        path = Path(tmp) / "config.yaml"
        path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
        with patch("socket.socket.connect", side_effect=RuntimeError("Network blocked")), patch("socket.socket.connect_ex", side_effect=RuntimeError("Network blocked")):
            orch = Orchestrator(str(path))
            try:
                results = []
                for task in ("17 × 23 kaçtır? Sadece sonucu yaz.", "Sentetik oyun prototipi için senaryo taslağı yaz."):
                    result = orch.handle(task)
                    if not result.final_text.strip() or not result.trace or result.episode_id is None:
                        raise RuntimeError("Incomplete orchestration result")
                    results.append({"task": task, "strategy": result.decision.strategy,
                                    "models": result.decision.used_models,
                                    "trace_steps": len(result.trace),
                                    "episode_recorded": True})
                print(json.dumps({"mode": "mock", "checks": results,
                                  "scope": "workflow smoke only, not semantic quality"}, ensure_ascii=False))
            finally:
                orch.memory.close()

if __name__ == "__main__":
    main()
