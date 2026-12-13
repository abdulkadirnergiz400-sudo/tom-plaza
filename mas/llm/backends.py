"""LLM arka uçları (backend).

Üç implementasyon:
- MockBackend       : deterministik, yerel, bağımlılıksız demo/test arka ucu
- OllamaBackend     : yerel Ollama sunucusu (http://localhost:11434)
- OpenAICompatBackend: LM Studio, vLLM, llama.cpp server, herhangi bir
                      OpenAI-uyumlu /v1/chat/completions ucuna

Tümü aynı `complete()` sözleşmesini uygular; hataları `mas.resilience.errors`
sınıflarına çevirir, böylece üst katman backend'den bağımsız davranır.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
import time
import urllib.error
import urllib.request
import urllib.parse
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from ..resilience.errors import OutputError, PermanentError, TransientError, classify


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _read_http_json(req, timeout):
    url = urllib.parse.urlsplit(req.full_url)
    if url.scheme not in ("http", "https") or not url.hostname or url.username or url.password:
        raise PermanentError("Invalid model endpoint")
    if url.scheme == "http" and url.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise PermanentError("Remote model endpoints require HTTPS")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    with opener.open(req, timeout=timeout) as resp:
        raw = resp.read(4 * 1024 * 1024 + 1)
    if len(raw) > 4 * 1024 * 1024:
        raise OutputError("Model response too large")
    return json.loads(raw.decode("utf-8"))


@dataclass
class LLMResult:
    text: str
    model_id: str
    latency_s: float
    tokens_in: int
    tokens_out: int
    confidence: float = 0.75


def estimate_tokens(text: str) -> int:
    """Dil bağımsız yaklaşık token sayacı (4 karakter ≈ 1 token)."""
    return max(1, len(text) // 4)


class LLMBackend(ABC):
    kind = "base"

    def __init__(self, options: dict[str, Any]) -> None:
        self.options = options

    @abstractmethod
    def complete(self, model_id: str, messages: list[dict[str, str]],
                 *, temperature: float = 0.2, max_tokens: int = 512) -> LLMResult:
        ...


# ---------------------------------------------------------------------------
# Mock arka uç — sistemi gerçek model olmadan uçtan uca çalıştırır
# ---------------------------------------------------------------------------

_STOPPOS = ["harika", "beğendim", "beğendim", "sevdim", "memnun", "muhteşem",
            "mükemmel", "çok iyi", "öneririm", "başarılı"]
_STOPNEG = ["berbat", "kötü", "sıkıldım", "pişman", "rezalet", "vasat",
            "başarısız", "önermem", "korkunç"]

_META_STOP = {"ve", "veya", "bir", "bu", "şu", "için", "çünkü", "ile", "da", "de",
              "mi", "olarak", "yani", "cevap", "sınıf", "sınıfı", "duygu",
              "durum", "yanıt", "doğru", "lütfen", "yaz", "the", "a", "is"}


class MockBackend(LLMBackend):
    """Beceri (skill) olasılığına göre doğru/yanlış üreten deterministik mock.

    Aynı (model, çağrı) girdisi → aynı çıktı. `fail_rate` ile geçici hata
    enjekte edilebilir (yeniden deneme / devre kesici demosu).
    """

    kind = "mock"

    def __init__(self, options: dict[str, Any]) -> None:
        super().__init__(options)
        self.skill = float(options.get("skill", 0.5))
        self.fail_rate = float(options.get("fail_rate", 0.0))
        self.latency_ms = float(options.get("latency_ms", 80))
        self._counter = 0

    def complete(self, model_id: str, messages: list[dict[str, str]],
                 *, temperature: float = 0.2, max_tokens: int = 512) -> LLMResult:
        t0 = time.perf_counter()
        time.sleep(self.latency_ms / 1000.0)
        self._counter += 1
        rng = random.Random(f"{model_id}:{self._counter}")  # nosec B311 - deterministic mock only, not secrets
        if rng.random() < self.fail_rate:
            raise TransientError(f"mock: enjekte edilen geçici hata ({model_id})")
        prompt = messages[-1]["content"]
        text = self._respond(prompt, rng)
        conf = min(0.97, 0.45 + self.skill * 0.5 + rng.random() * 0.08)
        return LLMResult(
            text=text,
            model_id=model_id,
            latency_s=time.perf_counter() - t0,
            tokens_in=estimate_tokens(prompt),
            tokens_out=estimate_tokens(text),
            confidence=round(conf, 2),
        )

    # -- görev türüne göre üretim ------------------------------------------
    def _respond(self, prompt: str, rng: random.Random) -> str:
        low = prompt.lower()

        # 0) Hakem (judge) isteği — en önce kontrol edilmeli
        if "kazanan:" in low:
            return self._judge(prompt, rng)

        # 1) Matematik: "17 × 23 kaçtır?"
        m = re.search(r"(-?\d+)\s*[×*]\s*(-?\d+)", prompt)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            correct = a * b
            if rng.random() < self.skill:
                return str(correct)
            wrong = correct + rng.choice([-1, 1]) * rng.randint(1, max(2, abs(correct) // 20))
            return str(wrong)

        # 2) Özetleme
        if "özetle" in low or "özet:" in low or "metni özetle" in low:
            if rng.random() < self.skill:
                return ("Özet: Şirket 2024'te %32 büyüyerek 1,4 milyar TL gelire "
                        "ulaştı; CEO Ayşe Demir 2025'te Avrupa pazarına açılmayı "
                        "planlıyor.")
            return ("Özet: Şirket 2024'te %32 büyüdü ve geliri arttı; "
                    "yönetim yeni pazarlara bakıyor.")

        # 3) Kod üretimi
        if "decorator" in low and "python" in low:
            if rng.random() < self.skill:
                return (
                    "import functools\nimport time\n\n"
                    "def retry(max_attempts=3, delay=0.5):\n"
                    "    def deco(fn):\n"
                    "        @functools.wraps(fn)\n"
                    "        def wrapper(*args, **kwargs):\n"
                    "            for attempt in range(max_attempts):\n"
                    "                try:\n"
                    "                    return fn(*args, **kwargs)\n"
                    "                except Exception:\n"
                    "                    if attempt == max_attempts - 1:\n"
                    "                        raise\n"
                    "                    time.sleep(delay * (attempt + 1))\n"
                    "        return wrapper\n"
                    "    return deco"
                )
            return (
                "def retry(fn):\n"
                "    def wrapper(*args, **kwargs):\n"
                "        return fn(*args, **kwargs)\n"
                "    return wrapper"
            )

        # 4) Duygu sınıflandırma — yalnızca tırnak içine alınmış metni analiz et
        q = re.search(r"[\"“']([^\"“”']{10,})[\"”']", prompt)
        if q:
            quote = q.group(1).lower()
            npos = sum(1 for w in _STOPPOS if w in quote)
            nneg = sum(1 for w in _STOPNEG if w in quote)
            if npos or nneg:
                true = "olumlu" if npos >= nneg else "olumsuz"
                if rng.random() < self.skill:
                    return f"Sınıf: {true}."
                return f"Sınıf: {'olumsuz' if true == 'olumlu' else 'olumlu'}."

        # 5) Genel yanıt
        head = prompt.strip().splitlines()[0][:120]
        return f"[yanıt] Görev işlendi ({head}). Kısa ve doğrudan cevap verildi."

    def _judge(self, prompt: str, rng: random.Random) -> str:
        tm = re.search(r"GÖREV:\s*(.*?)\s*\n\s*Adaylar", prompt, re.S | re.I)
        task = tm.group(1) if tm else prompt
        ideal = self._respond(task, rng)
        cands = re.findall(r"^([A-D])\)\s*(.+)$", prompt, re.M)
        if not cands:
            return "KAZANAN: A\nGerekçe: Varsayılan seçim."
        def sim(a: str, b: str) -> float:
            ta = {w for w in re.findall(r"[a-zçğıöşü0-9%]+", a.lower())
                  if w not in _META_STOP and len(w) > 1}
            tb = {w for w in re.findall(r"[a-zçğıöşü0-9%]+", b.lower())
                  if w not in _META_STOP and len(w) > 1}
            if not ta or not tb:
                return 0.0
            inter = len(ta & tb)
            return max(inter / len(ta | tb), inter / min(len(ta), len(tb)))
        best = max(cands, key=lambda c: sim(ideal, c[1]))
        return (f"KAZANAN: {best[0]}\n"
                f"Gerekçe: {best[0]} adayı görevin gerekliliklerini en eksiksiz "
                f"karşılıyor; yanıt net ve doğrulanabilir.")


# ---------------------------------------------------------------------------
# Gerçek HTTP backend'leri
# ---------------------------------------------------------------------------

class OllamaBackend(LLMBackend):
    kind = "ollama"

    def __init__(self, options: dict[str, Any]) -> None:
        super().__init__(options)
        self.base_url = options.get("base_url", "http://localhost:11434").rstrip("/")
        self.timeout = float(options.get("timeout", 120))

    def complete(self, model_id: str, messages: list[dict[str, str]],
                 *, temperature: float = 0.2, max_tokens: int = 512) -> LLMResult:
        payload = {
            "model": model_id,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }
        req = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        t0 = time.perf_counter()
        try:
            data = _read_http_json(req, self.timeout)
        except Exception as exc:
            raise classify(exc) from exc
        text = (data.get("message") or {}).get("content", "") or ""
        if not text.strip():
            raise OutputError(f"boş çıktı: {model_id}")
        return LLMResult(
            text=text,
            model_id=model_id,
            latency_s=time.perf_counter() - t0,
            tokens_in=int(data.get("prompt_eval_count") or estimate_tokens(json.dumps(messages))),
            tokens_out=int(data.get("eval_count") or estimate_tokens(text)),
        )


class OpenAICompatBackend(LLMBackend):
    kind = "openai_compat"

    def __init__(self, options: dict[str, Any]) -> None:
        super().__init__(options)
        self.base_url = options.get("base_url", "http://localhost:8000/v1").rstrip("/")
        self.api_key = options.get("api_key", "")
        self.timeout = float(options.get("timeout", 120))

    def complete(self, model_id: str, messages: list[dict[str, str]],
                 *, temperature: float = 0.2, max_tokens: int = 512) -> LLMResult:
        payload = {"model": model_id, "messages": messages,
                   "temperature": temperature, "max_tokens": max_tokens}
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
        )
        t0 = time.perf_counter()
        try:
            data = _read_http_json(req, self.timeout)
        except Exception as exc:
            raise classify(exc) from exc
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError) as exc:
            raise OutputError(f"beklenmeyen yanıt formatı: {exc}") from exc
        if not text.strip():
            raise OutputError(f"boş çıktı: {model_id}")
        usage = data.get("usage") or {}
        return LLMResult(
            text=text,
            model_id=model_id,
            latency_s=time.perf_counter() - t0,
            tokens_in=int(usage.get("prompt_tokens") or estimate_tokens(json.dumps(messages))),
            tokens_out=int(usage.get("completion_tokens") or estimate_tokens(text)),
        )


_BACKENDS = {
    "mock": MockBackend,
    "ollama": OllamaBackend,
    "openai_compat": OpenAICompatBackend,
}


def build_backend(kind: str, options: dict[str, Any]) -> LLMBackend:
    if kind == "free_gateway":
        from .free_gateway import FreeGateway
        return FreeGateway(options)
    if kind not in _BACKENDS:
        raise PermanentError(f"Bilinmeyen backend türü: {kind}")
    return _BACKENDS[kind](options)
