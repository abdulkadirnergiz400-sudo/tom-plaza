"""Hata sınıflandırma + yeniden deneme + devre kesici (circuit breaker).

Hata felsefesi
--------------
1. Her hata bir sınıfa ayrılır; sınıf, sistemin ne yapacağına karar verir:
   - TransientError  → üstel geri çekilmeyle yeniden dene
   - OutputError     → yeniden üret (model aynı görevi tekrar denesin)
   - CapabilityError → bu model bu görevi yapamaz → yedek zincire geç
   - PermanentError  → yeniden denemenin anlamı yok (model yok, 400 vb.)
2. Model başına devre kesici: üst üste eşik kadar başarısızlık → OPEN,
   süre dolunca HALF_OPEN (tek deneme), başarı → CLOSED.
3. Zincir tükenirse AllModelsFailedError → karar katmanı yeni aday ister.
"""
from __future__ import annotations

import random
import socket
import threading
import time
import urllib.error
from typing import Callable, TypeVar

T = TypeVar("T")


class MASError(Exception):
    """Tüm MAS hatalarının taban sınıfı."""

    retryable: bool = False
    kind: str = "base"


class TransientError(MASError):
    """Zaman aşımı / 429 / 5xx / bağlantı koptu — yeniden denenebilir."""

    retryable = True
    kind = "transient"


class OutputError(MASError):
    """Boş, bozuk veya şartlara uymayan çıktı — yeniden üretilmeli."""

    retryable = True
    kind = "output"


class CapabilityError(MASError):
    """Model görevi üstlenemedi (yetkinlik eksikliği / reddetti)."""

    retryable = False
    kind = "capability"


class PermanentError(MASError):
    """Model bulunamadı, istek hatalı vb. — yeniden deneme anlamsız."""

    retryable = False
    kind = "permanent"


class CircuitOpenError(PermanentError):
    """Devre kesici OPEN: model geçici olarak devre dışı."""

    kind = "circuit_open"


class AllModelsFailedError(MASError):
    """Yedek zincirin tamamı tükendi."""

    kind = "all_failed"


def classify(exc: BaseException) -> MASError:
    """Ham istisnaları MAS hata sınıflarına eşler."""
    if isinstance(exc, MASError):
        return exc
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return TransientError(f"zaman aşımı: {exc}")
    if isinstance(exc, ConnectionError):
        return TransientError(f"bağlantı hatası: {exc}")
    if isinstance(exc, urllib.error.HTTPError):
        code = exc.code
        if code == 429 or code >= 500:
            return TransientError(f"HTTP {code}: {exc.reason}")
        if code == 404:
            return PermanentError(f"HTTP 404: model/uydu bulunamadı ({exc.reason})")
        return PermanentError(f"HTTP {code}: {exc.reason}")
    if isinstance(exc, urllib.error.URLError):
        return TransientError(f"URL hatası: {exc.reason}")
    msg = str(exc).lower()
    if any(k in msg for k in ("429", "rate limit", "timeout", "temporar", "503", "502")):
        return TransientError(str(exc))
    return PermanentError(str(exc))


class CircuitBreaker:
    """Model başına durum makinesi: CLOSED → OPEN → HALF_OPEN → CLOSED."""

    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"

    def __init__(self, failure_threshold: int = 3, reset_timeout: float = 20.0,
                 half_open_probes: int = 1) -> None:
        self.failure_threshold = failure_threshold
        self.reset_timeout = reset_timeout
        self.half_open_probes = half_open_probes
        self.state = self.CLOSED
        self.failures = 0
        self.opened_at = 0.0
        self.probes = 0
        self._lock = threading.Lock()

    def allow(self) -> bool:
        with self._lock:
            if self.state == self.CLOSED:
                return True
            if self.state == self.OPEN:
                if time.time() - self.opened_at >= self.reset_timeout:
                    self.state = self.HALF_OPEN
                    self.probes = 1
                    return True
                return False
            # HALF_OPEN: sınırlı sayıda deneme
            if self.probes < self.half_open_probes:
                self.probes += 1
                return True
            return False

    def on_success(self) -> None:
        with self._lock:
            self.state = self.CLOSED
            self.failures = 0
            self.probes = 0

    def on_failure(self) -> None:
        with self._lock:
            self.failures += 1
            if self.state == self.HALF_OPEN or self.failures >= self.failure_threshold:
                self.state = self.OPEN
                self.opened_at = time.time()
                self.probes = 0

    @property
    def is_available(self) -> bool:
        return self.state == self.CLOSED or (
            self.state == self.OPEN
            and time.time() - self.opened_at >= self.reset_timeout
        )


class BreakerRegistry:
    """Tüm model devre kesicilerini konfigürasyonla yönetir."""

    def __init__(self, threshold: int = 3, reset_timeout: float = 20.0,
                 half_open_probes: int = 1) -> None:
        self._cfg = dict(failure_threshold=threshold, reset_timeout=reset_timeout,
                         half_open_probes=half_open_probes)
        self._breakers: dict[str, CircuitBreaker] = {}
        self._lock = threading.Lock()

    def get(self, model_id: str) -> CircuitBreaker:
        with self._lock:
            if model_id not in self._breakers:
                self._breakers[model_id] = CircuitBreaker(**self._cfg)
            return self._breakers[model_id]

    def states(self) -> dict[str, str]:
        return {mid: b.state for mid, b in self._breakers.items()}


class RetryPolicy:
    """Üstel geri çekilme + jitter. Sadece retryable hataları yineleyir."""

    def __init__(self, max_attempts: int = 3, base_delay: float = 0.15,
                 max_delay: float = 1.5, jitter: float = 0.30,
                 rng: random.Random | None = None) -> None:
        self.max_attempts = max(1, max_attempts)
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.jitter = jitter
        self._rng = rng or random.Random()  # nosec B311 - retry jitter only

    def run(self, fn: Callable[[], T], on_retry: Callable[[int, MASError, float], None] | None = None) -> T:
        last: MASError | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                return fn()
            except MASError as exc:
                last = exc
                if not exc.retryable or attempt == self.max_attempts:
                    raise
                delay = min(self.max_delay, self.base_delay * (2 ** (attempt - 1)))
                delay *= 1.0 + self._rng.uniform(-self.jitter, self.jitter)
                delay = max(0.05, delay)
                if on_retry:
                    on_retry(attempt, exc, delay)
                time.sleep(delay)
            except Exception as exc:  # sınıflandırılmamış istisna
                raise classify(exc) from exc
        raise last or MASError("retry başarısız")
