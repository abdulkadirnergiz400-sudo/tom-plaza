"""Yapılandırma yükleyici (YAML, yedek olarak JSON)."""
from __future__ import annotations

import json
import os
from typing import Any

try:
    import yaml  # type: ignore
except ImportError:  # pragma: no cover
    yaml = None


def load_config(path: str) -> dict[str, Any]:
    if not os.path.exists(path):
        raise FileNotFoundError(f"Yapılandırma dosyası bulunamadı: {path}")
    with open(path, "r", encoding="utf-8") as fh:
        raw = fh.read()
    if path.endswith(".json"):
        return json.loads(raw)
    if yaml is None:
        raise RuntimeError("pyyaml kurulu değil: pip install pyyaml")
    return yaml.safe_load(raw)
