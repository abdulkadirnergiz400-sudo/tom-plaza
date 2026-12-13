"""Orkestratör — sistemin yaşam döngüsü.

    görev → sınıflandır → hafızadan geri çağır → uzman ajanı seç
         → yönlendir (birincil + yedek zincir)
         → dayanıklı yürütme (retry + devre kesici + doğrulama)
         → karar (gate / ensemble / judge, gerekirse eskalasyon)
         → hatırla (çalışan bellek + episod + ders damıtımı)
         → telemetri (gecikme, token, maliyet, hata)

Her adım `trace` üzerinden gözlemlenebilir; bu bir chatbot döngüsü değil,
görev odaklı bir karar boru hattıdır.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from ..agents.agent import OutputValidator, build_messages, select_agent
from ..config import load_config
from ..decision.consensus import Candidate, Decision, DecisionEngine
from ..evaluation.benchmark import BenchmarkRunner
from ..llm.backends import LLMResult, build_backend
from ..memory.store import SharedMemory
from ..resilience.errors import (AllModelsFailedError, BreakerRegistry,
                                 CircuitOpenError, MASError, RetryPolicy)
from ..routing.router import CapabilityClassifier, ModelProfile, Router
from ..telemetry.metrics import MetricsLedger


@dataclass
class TaskResult:
    task: str
    final_text: str
    decision: Decision
    profile: Any
    trace: list[str] = field(default_factory=list)
    candidates: list[Candidate] = field(default_factory=list)
    cost_usd: float = 0.0
    latency_s: float = 0.0
    episode_id: int | None = None

    def show(self) -> None:
        print(f"  Karar      : {self.decision.strategy} · güven "
              f"{self.decision.confidence:.2f} · anlaşma "
              f"{self.decision.agreement:.2f}")
        print(f"  Gerekçe    : {self.decision.rationale}")
        first = self.final_text.replace("\n", "\n              ")
        print(f"  Yanıt      : {first}")
        print(f"  Kaynak     : {', '.join(self.decision.used_models)}")
        print(f"  Metrik     : {self.latency_s:.2f} sn · ${self.cost_usd:.6f}")


class Orchestrator:
    def __init__(self, config_path: str = "config.yaml") -> None:
        cfg = load_config(config_path)
        self.cfg = cfg
        syscfg = cfg.get("system", {})
        res = cfg.get("resilience", {})

        # -- modeller -------------------------------------------------------
        self.models: list[ModelProfile] = []
        for m in cfg.get("models", []):
            backend = build_backend(m.get("backend", "mock"), m)
            self.models.append(ModelProfile(
                id=m["id"],
                backend=backend,
                capabilities=set(m.get("capabilities", ["genel"])),
                cost_in=float(m.get("cost_in", 0.0)),
                cost_out=float(m.get("cost_out", 0.0)),
                latency_ms=float(m.get("latency_ms", 100)),
                context=int(m.get("context", 8192)),
                enabled=bool(m.get("enabled", True)),
                benchmark=bool(m.get("benchmark", True)),
            ))
        self.model_by_id = {m.id: m for m in self.models}

        # -- altyapı --------------------------------------------------------
        self.breakers = BreakerRegistry(
            threshold=int(res.get("circuit_failure_threshold", 3)),
            reset_timeout=float(res.get("circuit_reset_timeout", 20.0)),
            half_open_probes=int(res.get("half_open_probes", 1)),
        )
        self.retry = RetryPolicy(
            max_attempts=int(res.get("max_attempts", 3)),
            base_delay=float(res.get("base_delay", 0.15)),
            max_delay=float(res.get("max_delay", 1.5)),
            jitter=float(res.get("jitter", 0.30)),
        )
        self.classifier = CapabilityClassifier()
        self.router = Router(self.models, cfg.get("router", {}), self.breakers)
        self.memory = SharedMemory(cfg.get("memory", {}))
        self.decision = DecisionEngine(syscfg)
        self.metrics = MetricsLedger()
        self.validator = OutputValidator()
        self._initial_quality = {m.id: m.quality for m in self.models}
        self.remaining_calls = 0
        self.max_calls = min(12, max(1, int(syscfg.get("max_calls", 6))))
        self.max_ensemble = int(syscfg.get("max_ensemble", 3))

    # ------------------------------------------------------------------ API
    def handle(self, task: str, priority: int = 1) -> TaskResult:
        self.remaining_calls = self.max_calls
        t0 = time.perf_counter()
        trace: list[str] = []
        errors: list[str] = []

        # 1) sınıflandır
        profile = self.classifier.classify(task, priority)
        trace.append(f"profil: {profile.describe()}")

        # 2) ajan + hafıza
        agent = select_agent(profile)
        recall = self.memory.recall(task)
        context = recall
        trace.append(f"ajan: {agent.name} · hafıza: {self.memory.stats()}")

        # 3) plan
        strategy, want = self.decision.plan(profile)
        trace.append(f"plan: strateji={strategy} aday_hedefi={want}")

        # 4) yönlendirme
        chain = self.router.candidates(profile, k=self.max_ensemble)
        trace.append("yönlendirme skorları:")
        trace.extend(self.router.explain(profile, n=3))
        trace.append("zincir: " + " → ".join(m.id for m in chain))

        messages = build_messages(agent, profile, context)
        candidates: list[Candidate] = []
        cost_total = 0.0
        i = 0

        def judge_call(p, cs):
            nonlocal cost_total
            verdict = self._judge(p, cs, trace)
            cost_total += self._last_judge_cost
            return verdict

        def fetch(model: ModelProfile) -> None:
            nonlocal cost_total
            res, attempts, cost, err = self._call(model, messages, profile.kind)
            cost_total += cost
            if err:
                errors.append(f"{model.id}: {err}")
                trace.append(f"  {model.id}: BAŞARISIZ ({err}) — sıradaki model")
                return
            try:
                text = self.validator.validate(profile, res.text)
            except MASError as exc:
                errors.append(f"{model.id}: {exc}")
                trace.append(f"  {model.id}: doğrulama hatası ({exc})")
                return
            cand = Candidate(
                model_id=model.id, text=text,
                confidence=res.confidence, quality=model.quality,
                route_score=self.router.last_scores.get(model.id, {}).get("total", 0.5),
                latency_s=res.latency_s, cost_usd=cost, attempts=attempts)
            candidates.append(cand)
            trace.append(f"  {model.id}: OK ({res.latency_s:.2f}s, güven "
                         f"{cand.confidence:.2f}, deneme {attempts})")

        # 5) yürütme — hedef aday sayısına ulaşana kadar
        while i < len(chain) and len(candidates) < want:
            fetch(chain[i])
            i += 1

        # 6) karar (+ gerekirse eskalasyon)
        if not candidates:
            raise AllModelsFailedError(
                f"Tüm modeller başarısız: {errors}")
        dec = self.decision.decide(
            profile, candidates, strategy,
            judge_fn=judge_call)
        trace.append(f"karar: {dec.strategy} — {dec.rationale}")

        if dec.escalate and i < len(chain):
            trace.append("ESKALASYON: güven eşiği tutmadı, ek modeller çağrılıyor")
            while i < len(chain) and len(candidates) < self.max_ensemble:
                fetch(chain[i])
                i += 1
            strategy2 = "ensemble" if len(candidates) > 1 else "gate"
            dec = self.decision.decide(
                profile, candidates, strategy2,
                judge_fn=judge_call)
            trace.append(f"karar(2): {dec.strategy} — {dec.rationale}")

        latency = time.perf_counter() - t0

        # 7) hatırla
        self.memory.push("görev", task)
        self.memory.push("yanıt", dec.final_text)
        ep = self.memory.add_episode(
            task=task, kind=profile.kind, strategy=dec.strategy,
            models=dec.used_models, agreement=dec.agreement,
            cost_usd=cost_total, latency_s=latency,
            errors=errors, answer=dec.final_text)
        if dec.agreement < 0.75 and len(candidates) > 1:
            self.memory.add_lesson(
                f"'{profile.kind}' görevinde modeller arasında anlaşmazlık çıktı "
                f"(anlaşma {dec.agreement:.2f}); hakem/oylama ile çözüldü.",
                source="decision")

        return TaskResult(
            task=task, final_text=dec.final_text, decision=dec, profile=profile,
            trace=trace, candidates=candidates, cost_usd=cost_total,
            latency_s=latency, episode_id=ep)

    # -- tek model çağrısı (benchmark/judge için de kullanılır) -------------
    def _call(self, model: ModelProfile, messages: list[dict[str, str]],
              task_kind: str) -> tuple[LLMResult | None, int, float, str | None]:
        if not model.enabled or model.cost_in != 0 or model.cost_out != 0:
            return None, 0, 0.0, "model izinli değil"
        breaker = self.breakers.get(model.id)
        if not breaker.allow():
            return None, 0, 0.0, f"devre kesici AÇIK ({model.id})"
        attempts = 0

        def attempt() -> LLMResult:
            nonlocal attempts
            if self.remaining_calls <= 0:
                raise MASError("çağrı bütçesi tükendi")
            if attempts and not breaker.allow():
                raise CircuitOpenError("devre açık")
            self.remaining_calls -= 1
            attempts += 1
            try:
                res = model.backend.complete(model.id, messages)
                if not (res.text or "").strip():
                    from ..resilience.errors import OutputError
                    raise OutputError("boş çıktı")
                return res
            except MASError:
                breaker.on_failure()
                raise

        try:
            res = self.retry.run(attempt)
        except MASError as exc:
            self.metrics.record(model.id, task_kind, 0.0, 0, 0, 0.0,
                                attempts=attempts, error=exc.kind)
            return None, attempts, 0.0, f"{exc.kind}: {exc}"
        breaker.on_success()
        cost = model.est_cost(res.tokens_in, res.tokens_out)
        self.metrics.record(model.id, task_kind, res.latency_s, res.tokens_in,
                            res.tokens_out, cost, attempts=attempts)
        return res, attempts, cost, None

    def execute_direct(self, task: str, model: ModelProfile) -> dict[str, Any]:
        """Routing'i bypass edip tek modeli çalıştırır (benchmark için)."""
        self.remaining_calls = self.max_calls
        profile = self.classifier.classify(task)
        agent = select_agent(profile)
        messages = build_messages(agent, profile, "(doğrudan çalıştırma)")
        res, attempts, cost, err = self._call(model, messages, profile.kind)
        if err or res is None:
            raise MASError(err or "bilinmeyen hata")
        return {"text": res.text, "attempts": attempts, "cost_usd": cost,
                "latency_s": res.latency_s, "confidence": res.confidence}

    # -- hakem --------------------------------------------------------------
    def _judge(self, profile: Any, candidates: list[Candidate],
               trace: list[str]) -> tuple[int, str] | None:
        self._last_judge_cost = 0.0
        judge_id = self.decision.judge_model_id
        if not judge_id or judge_id not in self.model_by_id:
            return None
        judge = self.model_by_id[judge_id]
        letters = "ABCDEFGH"
        lines = "\n".join(
            f"{letters[i]}) {c.text}" for i, c in enumerate(candidates))
        prompt = (
            f"GÖREV:\n{profile.text}\n\n"
            f"Adaylar:\n{lines}\n\n"
            "Sen tarafsız bir hakemsin. En iyi adayı seç ve SADECE şu formatta "
            "yanıt ver:\nKAZANAN: <harf>\nGerekçe: <tek cümle>")
        res, attempts, cost, err = self._call(judge, [{"role": "user", "content": prompt}],
                                              "judge")
        self._last_judge_cost = cost
        if err or res is None:
            trace.append(f"  hakem {judge_id}: başarısız ({err}) → oylamaya dön")
            return None
        import re as _re
        m = _re.search(r"KAZANAN:\s*([A-H])", res.text, _re.I)
        if not m:
            trace.append(f"  hakem {judge_id}: yanıt ayrıştırılamadı → oylamaya dön")
            return None
        idx = letters.upper().index(m.group(1).upper())
        if idx >= len(candidates):
            return None
        trace.append(f"  hakem {judge_id}: {letters[idx]} seçildi "
                     f"({res.latency_s:.2f}s, {attempts} deneme)")
        return idx, f"hakem {judge_id} adayı {letters[idx]} işaret etti"

    # -- raporlar -----------------------------------------------------------
    def benchmark(self, verbose: bool = True) -> Any:
        runner = BenchmarkRunner(self, cfg=self.cfg.get("benchmark", {}),
                                 memory=self.memory)
        return runner.run(verbose=verbose)

    def report(self) -> None:
        print("\nSİSTEM RAPORU")
        print("-" * 62)
        print("Devre kesiciler:")
        for mid, state in sorted(self.breakers.states().items()):
            print(f"  {mid:<14} {state}")
        print("Model kalitesi (benchmark EMA → yönlendirme girdisi):")
        for m in sorted(self.models, key=lambda x: -x.quality):
            delta = m.quality - self._initial_quality[m.id]
            arrow = f" ({delta:+.2f})" if abs(delta) > 1e-9 else ""
            print(f"  {m.id:<14} {m.quality:.2f}{arrow}")
        print(f"Telemetri: {self.metrics.summary()}")
        print(f"Hafıza   : {self.memory.stats()}")
        self.metrics.dump("data/metrics.json")
