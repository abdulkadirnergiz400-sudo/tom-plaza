"""A dedicated SQLite writer lock lives for the entire serial run."""
import sqlite3
from contextlib import closing, contextmanager

from mas.artifacts.store import _check_path
from .errors import InvalidTransition
from .models import TaskStatus as S


class ExecutorBusy(RuntimeError):
    pass


@contextmanager
def exclusive(store):
    # Independent DB: never hold the artifact writer during user input or handler work.
    path = store.db.with_name("executor.lock.db")
    for suffix in ("", "-journal", "-wal", "-shm"):
        _check_path(path.with_name(path.name + suffix))
    with closing(sqlite3.connect(path, timeout=0)) as lock:
        try:
            lock.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            if "locked" not in str(exc).lower():
                raise
            raise ExecutorBusy("Another executor owns this workspace") from exc
        yield


def stop(graph, db, ident, owner, reason):
    task = graph._record(db, ident)
    claim = db.execute("SELECT * FROM execution_claims WHERE task_id=? AND owner=?",
                       (ident, owner)).fetchone()
    if not claim or task.status != S.RUNNING or claim["attempt"] != task.retries + 1:
        raise InvalidTransition("Claim mismatch")
    graph._event(db, task, reason)
    replayable = bool(claim["replayable"]) and not task.requires_approval
    interrupted = reason == "interrupted" or not replayable
    state = S.INTERRUPTED if interrupted else S.FAILED
    if not replayable:
        graph._event(db, task, "reconciliation_required")
    retry = (replayable and reason in ("transient", "interrupted")
             and task.retries < task.max_retries)
    if retry:
        graph._event(db, task, "retry")
        state = S.PENDING
    db.execute("UPDATE tasks SET status=?,retries=retries+?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
               (state.value, int(retry), ident))
    db.execute("DELETE FROM execution_claims WHERE task_id=?", (ident,))


def _recover(graph):
    """Internal: only called while the executor holds exclusive ownership."""
    with graph.store._write() as db:
        abandoned = db.execute("""SELECT c.task_id,c.owner FROM execution_claims c
            JOIN tasks t ON t.id=c.task_id WHERE t.project=? AND t.version=?""",
                               graph.scope).fetchall()
    if abandoned:
        graph.store.recover()
        with graph.store._write() as db:
            for ident, owner in abandoned:
                stop(graph, db, ident, owner, "interrupted")
