"""Local, trusted storage. Artifact contents are opaque, untrusted data."""
import hashlib
import json
import os
import re
import sqlite3
import stat
import threading
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .models import Artifact, ArtifactKind, ArtifactStatus

_WRITER = threading.Lock()
_SCHEMA = """
CREATE TABLE IF NOT EXISTS artifact_blobs (
    digest TEXT PRIMARY KEY,
    available INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS artifacts (
    id TEXT PRIMARY KEY,
    digest TEXT NOT NULL REFERENCES artifact_blobs(digest),
    kind TEXT NOT NULL,
    producer TEXT NOT NULL,
    meta TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS artifact_versions ON artifacts(kind, producer);
CREATE TABLE IF NOT EXISTS artifact_inputs (
    child TEXT NOT NULL REFERENCES artifacts(id),
    position INTEGER NOT NULL,
    parent TEXT NOT NULL REFERENCES artifacts(id),
    PRIMARY KEY(child, position)
);
"""


class IntegrityError(IOError):
    """Stored bytes are missing or no longer match the recorded digest."""


class SizeLimitError(ValueError):
    """The write or in-memory read exceeds its configured byte budget."""


def _check_path(path):
    # Check before resolving or traversing a directory, including dangling links.
    for part in (*reversed(path.parents), path):
        try:
            info = part.lstat()
        except FileNotFoundError:
            break
        if (stat.S_ISLNK(info.st_mode) or
                getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise IntegrityError(f"Linked storage path: {part}")
    return path


def _chunks(content, limit):
    if isinstance(content, str):
        # Bound encoding allocations, even for long runs of multibyte characters.
        previous_cr = False
        for start in range(0, len(content), 65536):
            part = content[start:start + 65536]
            if previous_cr and part.startswith("\n"):
                part = part[1:]
            previous_cr = part.endswith("\r")
            yield part.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
    elif isinstance(content, bytes):
        yield content
    else:
        remaining = limit
        while True:
            chunk = content.read(min(1024 * 1024, remaining + 1))
            if not isinstance(chunk, bytes):
                raise TypeError("Expected a binary stream")
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


def _digest(path):
    with path.open("rb") as stream:
        result = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
        return result.hexdigest()


class ArtifactStore:
    def __init__(self, root, *, max_artifact_bytes=256 * 1024**2, max_read_bytes=8 * 1024**2,
                 existing_only=False):
        for limit in (max_artifact_bytes, max_read_bytes):
            if type(limit) is not int or limit <= 0:
                raise ValueError("Byte limits must be positive integers")
        self.max_artifact_bytes = max_artifact_bytes
        self.max_read_bytes = max_read_bytes
        root = _check_path(Path(os.path.abspath(root)))
        self.db = root / "data" / "tom_core.db"
        self.directory = root / "artifacts"
        self.tmp = self.directory / "tmp"
        self.quarantine = self.directory / "quarantine"
        self.existing_only = existing_only
        if existing_only:
            # A targeted delivery must not run repository-wide startup recovery.
            if not _check_path(self.db).is_file() or not _check_path(self.tmp).is_dir():
                raise IntegrityError("Existing workspace required")
            self.recovery = None
            return
        for directory in (self.db.parent, self.tmp, self.quarantine):
            _check_path(directory).mkdir(parents=True, exist_ok=True)
        with _WRITER, self._connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(_SCHEMA)
        self.recovery = self.recover()

    @contextmanager
    def _connection(self):
        for suffix in ("", "-wal", "-shm", "-journal"):
            _check_path(self.db.with_name(self.db.name + suffix))
        path = self.db.as_uri() + "?mode=rw" if self.existing_only else self.db
        with closing(sqlite3.connect(path, timeout=5, uri=self.existing_only)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=NORMAL")
            yield db

    @contextmanager
    def _write(self):
        # Open on the calling thread. Only one writer is active at a time.
        with _WRITER, self._connection() as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def _path(self, digest):
        if not re.fullmatch("[a-f0-9]{64}", digest):
            raise IntegrityError("Invalid digest")
        return _check_path(self.directory / digest[:2] / digest)

    def _is_valid(self, digest):
        path = self._path(digest)
        return path.is_file() and _digest(path) == digest

    def recover(self):
        """Quarantine uncommitted files and flag unavailable shared blobs."""
        report = {"quarantined": [], "unavailable": []}
        with self._write() as db:
            known = {r[0] for r in db.execute("SELECT digest FROM artifact_blobs")}
            for path in _check_path(self.tmp).iterdir():
                _check_path(path)
                if path.is_file() and re.fullmatch("[a-f0-9]{32}", path.name):
                    path.unlink()
            buckets = self.directory.glob("[0-9a-f][0-9a-f]")
            for path in (p for bucket in buckets for p in _check_path(bucket).iterdir()):
                _check_path(path)
                if not path.is_file() or not re.fullmatch("[a-f0-9]{64}", path.name):
                    continue
                if path.name not in known or path != self._path(path.name):
                    self._isolate(path)
                    report["quarantined"].append(path.name)
            for digest in sorted(known):
                ok = self._is_valid(digest)
                if not ok:
                    report["unavailable"].append(digest)
                    path = self._path(digest)
                    if path.is_file():
                        self._isolate(path)
                        report["quarantined"].append(digest)
                db.execute("UPDATE artifact_blobs SET available=? WHERE digest=?", (ok, digest))
        return report

    def _isolate(self, path):
        target = self.quarantine / (path.name + "-" + uuid4().hex)
        os.replace(_check_path(path), _check_path(target))

    def write_atomic(self, content, *, kind, producer_task_id, inputs=(), meta=None):
        """Accept text, binary bytes or an open binary stream. Never execute content."""
        with self.publication(content, kind=kind, producer_task_id=producer_task_id,
                              inputs=inputs, meta=meta) as (_, item):
            return item

    @contextmanager
    def publication(self, content, *, kind, producer_task_id, inputs=(), meta=None):
        """Allow related DB updates before commit. Do not nest writer contexts."""
        kind = ArtifactKind(kind)
        parents = tuple(inputs)
        if not isinstance(producer_task_id, str) or not producer_task_id.strip():
            raise ValueError("Missing producer")
        if meta is not None and not isinstance(meta, dict):
            raise TypeError("Expected metadata object")
        metadata = json.dumps(meta or {}, allow_nan=False)
        record = uuid4().hex
        tmp = self.tmp / record
        with self._write() as db:
            for parent in parents:
                self._get(db, parent)
            try:
                sha = hashlib.sha256()
                with _check_path(tmp).open("xb") as out:
                    size = 0
                    for chunk in _chunks(content, self.max_artifact_bytes):
                        size += len(chunk)
                        if size > self.max_artifact_bytes:
                            raise SizeLimitError("Artifact exceeds write limit")
                        sha.update(chunk)
                        out.write(chunk)
                    out.flush()
                    os.fsync(out.fileno())
                digest = sha.hexdigest()
                path = self._path(digest)
                path.parent.mkdir(exist_ok=True)
                if not self._is_valid(digest):
                    if path.exists():
                        self._isolate(path)
                    os.replace(_check_path(tmp), _check_path(path))
                db.execute("""INSERT INTO artifact_blobs VALUES (?, 1)
                    ON CONFLICT(digest) DO UPDATE SET available=1""", (digest,))
                db.execute("INSERT INTO artifacts VALUES (?,?,?,?,?,?,?)",
                           (record, digest, kind.value, producer_task_id, metadata,
                            ArtifactStatus.DRAFT.value, datetime.now(timezone.utc).isoformat()))
                db.executemany("INSERT INTO artifact_inputs VALUES (?,?,?)",
                               ((record, i, p) for i, p in enumerate(parents)))
                yield db, self._get(db, record)
            finally:
                _check_path(tmp).unlink(missing_ok=True)

    def _get(self, db, record):
        row = db.execute("SELECT * FROM artifacts WHERE id=?", (record,)).fetchone()
        if row is None:
            raise KeyError(record)
        parents = db.execute("SELECT parent FROM artifact_inputs WHERE child=? ORDER BY position",
                             (record,))
        return Artifact(record, row["digest"], ArtifactKind(row["kind"]), row["producer"],
                        tuple(r[0] for r in parents), self._path(row["digest"]),
                        json.loads(row["meta"]), ArtifactStatus(row["status"]), row["created_at"])

    def get(self, record):
        with self._connection() as db:
            return self._get(db, record)

    def versions(self, kind, producer):
        with self._connection() as db:
            rows = db.execute("""SELECT id FROM artifacts WHERE kind=? AND producer=?
                                 ORDER BY rowid DESC""", (ArtifactKind(kind).value, producer))
            return [self._get(db, r[0]) for r in rows]

    def lineage(self, record):
        with self._connection() as db:
            pending = list(reversed(self._get(db, record).inputs))
            seen = set()
            result = []
            while pending:
                current = pending.pop()
                if current not in seen:
                    seen.add(current)
                    item = self._get(db, current)
                    result.append(item)
                    pending.extend(reversed(item.inputs))
            return result

    @contextmanager
    def open_verified_bytes(self, record, *, for_validation=False):
        """Check status and hash before exposing a seekable binary stream."""
        item = self.get(record)
        if item.status != ArtifactStatus.VERIFIED and not (
                for_validation and item.status == ArtifactStatus.DRAFT):
            raise PermissionError(record)
        with self._connection() as db:
            if not db.execute("SELECT available FROM artifact_blobs WHERE digest=?",
                              (item.content_hash,)).fetchone()[0]:
                raise IntegrityError(record)
        try:
            stream = _check_path(item.path).open("rb")
        except FileNotFoundError as exc:
            raise IntegrityError(record) from exc
        with stream:
            sha = hashlib.sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                sha.update(chunk)
            if sha.hexdigest() != item.content_hash:
                raise IntegrityError(record)
            stream.seek(0)
            yield stream

    def read(self, record, *, for_validation=False):
        with self.open_verified_bytes(record, for_validation=for_validation) as stream:
            if os.fstat(stream.fileno()).st_size > self.max_read_bytes:
                raise SizeLimitError("Use open_verified_bytes for large artifacts")
            data = stream.read(self.max_read_bytes + 1)
            if len(data) > self.max_read_bytes:
                raise SizeLimitError("Read limit exceeded")
            return data

    def decide(self, record, status):
        status = ArtifactStatus(status)
        with self._write() as db:
            item = self._get(db, record)
            if item.status != ArtifactStatus.DRAFT or status == ArtifactStatus.DRAFT:
                raise ValueError("Expected a final decision on a draft")
            if status == ArtifactStatus.VERIFIED and not self._is_valid(item.content_hash):
                raise IntegrityError(record)
            db.execute("UPDATE artifacts SET status=? WHERE id=?", (status.value, record))
            return self._get(db, record)
