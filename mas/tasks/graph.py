"""Persistent DAG and state changes only. No scheduling or tool calls."""
import graphlib
import hashlib
import json
import re
from contextlib import contextmanager
from dataclasses import replace

from mas.artifacts import ArtifactStatus, IntegrityError
from .errors import CycleError, InvalidTransition, UnknownDependencyError
from .models import TaskRecord, TaskStatus as S

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY, project TEXT NOT NULL, version TEXT NOT NULL,
    kind TEXT NOT NULL, inputs TEXT NOT NULL, params TEXT NOT NULL,
    params_hash TEXT NOT NULL, requires_approval INTEGER NOT NULL,
    max_retries INTEGER NOT NULL, retries INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL, output_id TEXT UNIQUE REFERENCES artifacts(id),
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(project, version, id)
);
CREATE TABLE IF NOT EXISTS task_edges (
    project TEXT NOT NULL, version TEXT NOT NULL,
    task_id TEXT NOT NULL, depends_on TEXT NOT NULL,
    PRIMARY KEY(task_id, depends_on),
    FOREIGN KEY(project, version, task_id) REFERENCES tasks(project, version, id),
    FOREIGN KEY(project, version, depends_on) REFERENCES tasks(project, version, id)
);
CREATE TABLE IF NOT EXISTS task_artifacts (
    id TEXT PRIMARY KEY REFERENCES artifacts(id), project TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS execution_claims (
    task_id TEXT PRIMARY KEY REFERENCES tasks(id), owner TEXT NOT NULL,
    attempt INTEGER NOT NULL, replayable INTEGER NOT NULL,
    started TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS operator_decisions (
    project TEXT NOT NULL, version TEXT NOT NULL, task_id TEXT NOT NULL,
    attempt INTEGER NOT NULL, operator_hash TEXT NOT NULL, decision TEXT NOT NULL,
    decided TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(project, version, task_id, attempt),
    FOREIGN KEY(project, version, task_id) REFERENCES tasks(project, version, id)
);
CREATE TABLE IF NOT EXISTS execution_events (
    seq INTEGER PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id),
    attempt INTEGER NOT NULL, event TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


MAX_PARAMS_BYTES = 65536
MAX_INPUTS = 256
MAX_KIND_BYTES = 128


def _params(value):
    # Bound traversal before sorting keys or encoding a large nested object.
    remaining = MAX_PARAMS_BYTES

    def visit(node, depth):
        nonlocal remaining
        remaining -= 1
        if depth > 32 or remaining < 0:
            raise ValueError("Parameters too large or deeply nested")
        if type(node) is str:
            if len(node) > remaining + 1:
                raise ValueError("Parameter string too long")
            remaining -= len(node)
        elif type(node) in (list, dict):
            if len(node) > remaining:
                raise ValueError("Too many parameters")
            if type(node) is dict:
                for key, child in node.items():
                    if type(key) is not str:
                        raise ValueError("Expected JSON string keys")
                    visit(key, depth + 1)
                    visit(child, depth + 1)
            else:
                for child in node:
                    visit(child, depth + 1)
        elif node is not None and type(node) not in (bool, int, float):
            raise ValueError("Expected JSON parameters")
        elif type(node) is int:
            if node.bit_length() > 4096:
                raise ValueError("Integer too large")
            remaining -= len(str(node)) - 1

    visit(value, 0)
    encoded = _json(value)
    if len(encoded.encode("utf-8")) > MAX_PARAMS_BYTES:
        raise ValueError("Parameter JSON exceeds byte limit")
    return encoded


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def _hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _order(edges):
    sorter = graphlib.TopologicalSorter(edges)
    try:
        sorter.prepare()
    except graphlib.CycleError as exc:
        raise CycleError(exc.args[1]) from exc
    order = []
    while sorter.is_active():
        layer = sorted(sorter.get_ready())
        order.extend(layer)
        sorter.done(*layer)
    return order


def _name(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected a nonempty string")
    return value


class TaskGraph:
    def __init__(self, store, project, app_version):
        self.store = store
        self.scope = (_name(project), _name(app_version))
        if store.existing_only:
            return
        # executescript implicitly commits the transaction opened by _write.
        with store._write() as db:
            for sql in _SCHEMA.split(";"):
                if sql.strip():
                    db.execute(sql)

    @contextmanager
    def _snapshot(self):
        with self.store._connection() as db:
            db.execute("BEGIN")
            yield db

    def _edges(self, db):
        edges = {r[0]: [] for r in db.execute(
            "SELECT id FROM tasks WHERE project=? AND version=?", self.scope)}
        for child, parent in db.execute(
                "SELECT task_id,depends_on FROM task_edges WHERE project=? AND version=?",
                self.scope):
            edges[child].append(parent)
        return edges

    def topological_order(self):
        with self._snapshot() as db:
            return _order(self._edges(db))

    def _artifact(self, db, ident):
        if not db.execute("SELECT 1 FROM task_artifacts WHERE id=? AND project=?",
                          (ident, self.scope[0])).fetchone():
            raise KeyError(ident)
        return self.store._get(db, ident)

    def _bind(self, db, item):
        db.execute("INSERT INTO task_artifacts VALUES (?,?)", (item.id, self.scope[0]))

    def import_input(self, content, *, kind, meta=None):
        """Register new external data as a project-local draft."""
        with self.store.publication(content, kind=kind, producer_task_id="import:" + self.scope[0],
                                    meta=meta) as (db, item):
            self._bind(db, item)
            return item

    def _available(self, db, item):
        row = db.execute("SELECT available FROM artifact_blobs WHERE digest=?",
                         (item.content_hash,)).fetchone()
        return bool(row and row[0] and self.store._is_valid(item.content_hash))

    def _allowed(self, db, kind, inputs):
        for ident in inputs:
            item = self._artifact(db, ident)
            if item.status != ArtifactStatus.VERIFIED and not (
                    kind == "validate" and item.status == ArtifactStatus.DRAFT):
                return False
            if not self._available(db, item):
                return False
        return True

    def _record(self, db, ident, *, check_waiting=False):
        r = db.execute("SELECT * FROM tasks WHERE project=? AND version=? AND id=?",
                       (*self.scope, ident)).fetchone()
        if not r:
            raise KeyError(ident)
        deps = db.execute("""SELECT t.id,t.status,t.output_id FROM task_edges e JOIN tasks t
                            ON t.id=e.depends_on WHERE e.task_id=? ORDER BY t.id""",
                          (ident,)).fetchall()
        status = S(r["status"])
        if _hash(r["params"]) != r["params_hash"]:
            raise IntegrityError(f"Invalid persisted parameters: {ident}")
        params = json.loads(r["params"])
        inputs = tuple(json.loads(r["inputs"]))
        parents = tuple(d[0] for d in deps)
        expected = self._identity(r["kind"], params, inputs, parents,
                                  bool(r["requires_approval"]), r["max_retries"])
        if expected != ident:
            raise IntegrityError(f"Task definition does not match its ID: {ident}")
        if status == S.PENDING or (check_waiting and status == S.AWAITING_APPROVAL):
            # A draft may only cross an edge as a declared validation input.
            if (any(d["status"] != S.SUCCEEDED.value or not d["output_id"] for d in deps)
                    or not self._allowed(db, r["kind"], inputs)
                    or not self._allowed(db, None, [d["output_id"] for d in deps
                                                    if d["output_id"] not in inputs])):
                status = S.BLOCKED
        return TaskRecord(kind=r["kind"], inputs=inputs, params=params,
                          requires_approval=bool(r["requires_approval"]), max_retries=r["max_retries"],
                          id=ident, dependencies=parents, status=status,
                          retries=r["retries"], output_id=r["output_id"])

    def get(self, ident):
        with self._snapshot() as db:
            return self._record(db, ident)

    def ready_tasks(self):
        with self._snapshot() as db:
            return [r for key in _order(self._edges(db))
                    if (r := self._record(db, key)).status == S.PENDING]

    def add_task(self, task, depends_on=()):
        with self.store._write() as db:
            return self._add(db, task, depends_on)

    def add_batch(self, specs):
        """Map local names to (Task, dependency names). Reject cycles before hashing."""
        edges = {name: tuple(deps) for name, (_, deps) in specs.items()}
        for parents in edges.values():
            for parent in parents:
                if parent not in specs:
                    raise UnknownDependencyError(parent)
        result = {}
        with self.store._write() as db:
            for name in _order(edges):
                result[name] = self._add(db, specs[name][0], [result[p].id for p in edges[name]])
        return result

    def _identity(self, kind, params, inputs, dependencies, approval, retries):
        return _hash(_json([*self.scope, kind, params, inputs, dependencies, approval, retries]))

    def _add(self, db, task, depends_on):
        if (type(task.kind) is not str or len(task.kind) > MAX_KIND_BYTES
                or not re.fullmatch(r"[a-z][a-z0-9_.-]*", task.kind)):
            raise ValueError("Invalid task kind")
        if (type(task.inputs) not in (tuple, list) or len(task.inputs) > MAX_INPUTS
                or any(type(i) is not str or not re.fullmatch(r"[0-9a-f]{32}", i)
                       for i in task.inputs)):
            raise ValueError("Invalid artifact inputs")
        if not isinstance(task.params, dict) or type(task.requires_approval) is not bool:
            raise TypeError("Invalid parameters or approval flag")
        if type(task.max_retries) is not int or task.max_retries < 0:
            raise ValueError("Invalid retry limit")
        params = _params(task.params)
        inputs = tuple(task.inputs)
        for ident in inputs:
            self._artifact(db, ident)
        deps = sorted(set(depends_on))
        for parent in deps:
            if not db.execute("SELECT 1 FROM tasks WHERE project=? AND version=? AND id=?",
                              (*self.scope, parent)).fetchone():
                raise UnknownDependencyError(parent)
        approval = task.requires_approval or task.kind in ("scout.fetch", "deliver")
        key = self._identity(task.kind, json.loads(params), inputs, deps, approval, task.max_retries)
        # Immutable nodes can only reference existing nodes. Batch aliases are
        # checked independently before they are resolved to content-based IDs.
        db.execute("""INSERT INTO tasks(id,project,version,kind,inputs,params,params_hash,
                   requires_approval,max_retries,status) VALUES (?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO NOTHING""",
                   (key, *self.scope, task.kind, _json(inputs), params, _hash(params),
                    approval, task.max_retries, S.PENDING.value))
        db.executemany("INSERT OR IGNORE INTO task_edges VALUES (?,?,?,?)",
                       ((*self.scope, key, p) for p in deps))
        record = self._record(db, key)
        if record.status == S.SUCCEEDED:
            item = self._artifact(db, record.output_id)
            if item.status == ArtifactStatus.REJECTED or not self._available(db, item):
                raise IntegrityError(record.output_id)
            return replace(record, reused=True)
        return record

    def _input(self, ident, index):
        task = self.get(ident)
        if task.status != S.RUNNING:
            raise PermissionError("Input access requires RUNNING")
        return task.inputs[index], task.kind == "validate"

    def read_input(self, ident, index):
        record, validation = self._input(ident, index)
        return self.store.read(record, for_validation=validation)

    def open_input(self, ident, index):
        """Stream a scoped input under the same policy as read_input()."""
        self._input(ident, index)
        return self._open_running(ident, index)

    @contextmanager
    def _open_running(self, ident, index):
        record, validation = self._input(ident, index)
        with self.store.open_verified_bytes(record, for_validation=validation) as stream:
            yield stream

    def transition(self, ident, target, *, approved=False):
        """Approval transitions are reserved for the operator gate."""
        target = S(target)
        if approved is not False:
            raise InvalidTransition("Caller approval is not an authorization record")
        with self.store._write() as db:
            return self._transition(db, ident, target)

    def _transition(self, db, ident, target):
        """Share the transition rules with atomic, scoped management operations."""
        task = self._record(db, ident)
        if db.execute("SELECT 1 FROM execution_claims WHERE task_id=?", (ident,)).fetchone():
            raise InvalidTransition("Executor owns task")
        start = S.AWAITING_APPROVAL if task.requires_approval else S.RUNNING
        allowed = {
            S.BLOCKED: {S.CANCELLED},
            S.PENDING: {start, S.CANCELLED},
            S.AWAITING_APPROVAL: {S.CANCELLED},
            S.RUNNING: {S.FAILED, S.INTERRUPTED, S.CANCELLED},
            S.INTERRUPTED: {S.FAILED, S.CANCELLED},
            S.FAILED: {S.PENDING} if task.retries < task.max_retries else set(),
        }
        if target not in allowed.get(task.status, set()):
            raise InvalidTransition((task.status, target))
        if target == S.RUNNING and not self._allowed(db, task.kind, task.inputs):
            raise InvalidTransition("Unavailable input")
        db.execute("""UPDATE tasks SET status=?,retries=retries+?,updated_at=CURRENT_TIMESTAMP
                      WHERE id=?""", (target.value, int(target == S.PENDING), ident))
        return self._record(db, ident)

    def complete(self, ident, content, *, kind, meta=None):
        """Publish a draft and mark success together, without running any task."""
        return self._publish(ident, content, kind=kind, meta=meta)

    def _publish(self, ident, content, *, kind, meta=None, owner=None, decision=None):
        task = self.get(ident)
        if task.status != S.RUNNING:
            raise InvalidTransition(task.status)
        with self.store.publication(content, kind=kind, producer_task_id=ident,
                                    inputs=task.inputs, meta=meta) as (db, item):
            current = self._record(db, ident)
            claim = db.execute("SELECT owner FROM execution_claims WHERE task_id=?", (ident,)).fetchone()
            if (claim[0] if claim else None) != owner:
                raise InvalidTransition("Executor ownership changed")
            if current.status != S.RUNNING or not self._allowed(db, task.kind, task.inputs):
                raise InvalidTransition("Task or inputs changed")
            self._bind(db, item)
            if decision is not None:
                if current.kind != "validate" or len(current.inputs) != 1 or not claim:
                    raise InvalidTransition("Unexpected validation decision")
                if db.execute("UPDATE artifacts SET status=? WHERE id=? AND status='draft'",
                              (decision.value, current.inputs[0])).rowcount != 1:
                    raise InvalidTransition("Expected a draft")
                self._event(db, current, decision.value)
            db.execute("""UPDATE tasks SET status=?,output_id=?,updated_at=CURRENT_TIMESTAMP
                          WHERE id=?""", (S.SUCCEEDED.value, item.id, ident))
            if claim:
                db.execute("DELETE FROM execution_claims WHERE task_id=?", (ident,))
                self._event(db, current, "succeeded")
            return item

    @staticmethod
    def _event(db, task, event):
        db.execute("INSERT INTO execution_events(task_id,attempt,event) VALUES (?,?,?)",
                   (task.id, task.retries + 1, event))
