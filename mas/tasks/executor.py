"""Trusted local functions only. No handler is loaded from task data."""
import sqlite3
from dataclasses import dataclass
from uuid import uuid4

from mas.artifacts import ArtifactKind, ArtifactStatus
from .approval import ApprovalGate, _Decision
from .errors import InvalidTransition
from .models import TaskStatus as S
from .recovery import exclusive, _recover, stop


class RetryableError(Exception):
    """Explicit transient failure of a pure handler."""


@dataclass(frozen=True)
class Handler:
    function: object
    output: ArtifactKind
    pure: bool = False


@dataclass(frozen=True)
class Result:
    data: bytes
    decision: ArtifactStatus | None = None


class TaskExecutor:
    def __init__(self, graph, handlers, gate=None):
        self.graph = graph
        self.handlers = dict(handlers)
        self.gate = gate
        if gate is not None and type(gate) is not ApprovalGate:
            raise TypeError("Expected operator gate")
        for handler in self.handlers.values():
            if (type(handler) is not Handler or not callable(handler.function)
                    or type(handler.pure) is not bool):
                raise TypeError("Invalid handler registration")
            ArtifactKind(handler.output)

    def _claim(self, task, handler, owner, *, recheck=None):
        graph = self.graph
        gated = task.requires_approval or not handler.pure
        decision = None
        if gated:
            with graph.store._write() as db:
                task = graph._record(db, task.id, check_waiting=True)
                if task.status == S.PENDING:
                    db.execute("UPDATE tasks SET status='awaiting_approval', updated_at=CURRENT_TIMESTAMP "
                               "WHERE id=?", (task.id,))
                    graph._event(db, task, "approval_required")
                elif task.status != S.AWAITING_APPROVAL:
                    return False
            if self.gate is None:
                return False
            try:
                decision = self.gate._prompt(graph.scope, task)
            except (PermissionError, EOFError, OSError):
                decision = None
        with graph.store._write() as db:
            now = graph._record(db, task.id, check_waiting=True)
            expected = S.AWAITING_APPROVAL if gated else S.PENDING
            if now.status != expected or task.retries != now.retries:
                return False
            attempt = now.retries + 1
            if gated:
                if (type(decision) is not _Decision or decision.scope != graph.scope
                        or decision.task_id != now.id or decision.attempt != attempt
                        or decision.action not in ("approved", "rejected")):
                    graph._event(db, now, "permission_denied")
                    return False
                if recheck is not None:
                    recheck()
                db.execute("""INSERT INTO operator_decisions
                    (project,version,task_id,attempt,operator_hash,decision) VALUES (?,?,?,?,?,?)""",
                           (*graph.scope, now.id, attempt, decision.operator_hash, decision.action))
                graph._event(db, now, decision.action)
                if decision.action == "rejected":
                    db.execute("UPDATE tasks SET status='cancelled', updated_at=CURRENT_TIMESTAMP "
                               "WHERE id=?", (now.id,))
                    graph._event(db, now, "cancelled")
                    return False
            db.execute("INSERT INTO execution_claims(task_id,owner,attempt,replayable) VALUES (?,?,?,?)",
                       (now.id, owner, attempt, int(not gated)))
            db.execute("UPDATE tasks SET status='running', updated_at=CURRENT_TIMESTAMP WHERE id=?",
                       (now.id,))
            graph._event(db, now, "local_permitted" if not gated else "external_intent")
            return True

    def _execute(self, task, handler, owner):
        graph = self.graph
        try:
            inputs = []
            remaining = graph.store.max_read_bytes
            for i in range(len(task.inputs)):
                with graph.open_input(task.id, i) as stream:
                    data = stream.read(remaining + 1)
                remaining -= len(data)
                if remaining < 0:
                    raise ValueError("Aggregate input limit")
                inputs.append(data)
            result = handler.function(tuple(inputs), task.params)
            if type(result) is not Result or type(result.data) is not bytes:
                raise TypeError("Expected binary result")
            if task.kind == "validate":
                if (type(result.decision) is not ArtifactStatus
                        or result.decision == ArtifactStatus.DRAFT
                        or handler.output != ArtifactKind.VALIDATION_REPORT):
                    raise ValueError("Invalid validation result")
            elif result.decision is not None:
                raise ValueError("Only validation may decide")
            graph._publish(task.id, result.data, kind=handler.output,
                           decision=result.decision, owner=owner)
        except Exception as exc:
            if isinstance(exc, RetryableError):
                reason = "transient"
            elif isinstance(exc, (sqlite3.Error, OSError)):
                reason = "storage_error"
            elif isinstance(exc, (TypeError, ValueError, InvalidTransition)):
                reason = "invalid_result"
            else:
                reason = "handler_error"
            with graph.store._write() as db:
                stop(graph, db, task.id, owner, reason)

    def resume_delivery(self, ident, recheck, notice):
        """Limit this invocation to one waiting delivery, never recover other claims."""
        return self.resume_approval(ident, "deliver", recheck, notice)

    def resume_approval(self, ident, kind, recheck, notice):
        if kind not in ("scout.resolve", "scout.fetch", "deliver"):
            raise InvalidTransition("Unsupported approval")
        graph = self.graph
        handler = self.handlers[kind]
        with exclusive(graph.store):
            recheck()
            task = graph.get(ident)
            if (task.kind != kind or not task.requires_approval or handler.pure
                    or task.status != S.AWAITING_APPROVAL or self.gate is None):
                raise InvalidTransition("Not a waiting approval")
            notice()
            owner = uuid4().hex
            if self._claim(task, handler, owner, recheck=recheck):
                self._execute(task, handler, owner)
            return graph.get(ident)

    def run(self, *, max_steps=100, only=None):
        """Run serially. An unavailable gate or handler never starts a task."""
        if type(max_steps) is not int or not 1 <= max_steps <= 10000:
            raise ValueError("Invalid step limit")
        graph = self.graph
        attempted = set()
        count = 0
        with exclusive(graph.store):
            _recover(graph)
            while count < max_steps:
                for key in graph.topological_order():
                    if only is not None and key != only:
                        continue
                    task = graph.get(key)
                    if task.status not in (S.PENDING, S.AWAITING_APPROVAL):
                        continue
                    token = (key, task.retries)
                    if token in attempted:
                        continue
                    attempted.add(token)
                    handler = self.handlers.get(task.kind)
                    if handler is None:
                        with graph.store._write() as db:
                            graph._event(db, task, "unregistered")
                        continue
                    owner = uuid4().hex
                    if self._claim(task, handler, owner):
                        self._execute(task, handler, owner)
                        count += 1
                        break
                else:
                    break
        return count
