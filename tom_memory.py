"""Local corporate archive. Trust decisions belong to the calling controller."""
import sqlite3, time, uuid, hashlib, re
from pathlib import Path

KINDS = {'user','corporate','experience','skill','reference','performance'}
class Archive:
    def __init__(self, path='data/archive.db'):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db=sqlite3.connect(path)
        self.db.row_factory=sqlite3.Row
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.executescript('''CREATE TABLE IF NOT EXISTS archive(id TEXT PRIMARY KEY, project TEXT NOT NULL, kind TEXT NOT NULL, body TEXT NOT NULL, source TEXT NOT NULL, version TEXT NOT NULL, status TEXT NOT NULL, created REAL NOT NULL, expires REAL, digest TEXT NOT NULL, UNIQUE(project,kind,digest,source,version));
        CREATE VIRTUAL TABLE IF NOT EXISTS archive_search USING fts5(id UNINDEXED, body, tokenize='unicode61');''')
    def add(self, project, kind, body, source, version='1', ttl=None):
        if kind not in KINDS or not all(isinstance(x,str) and x.strip() for x in (project,body,source,version)) or len(body)>100000:
            raise ValueError('Invalid archive record')
        if ttl is not None and ttl<=0: raise ValueError('Invalid TTL')
        digest=hashlib.sha256(body.encode()).hexdigest(); ident=uuid.uuid4().hex; now=time.time()
        with self.db:
            cur=self.db.execute('INSERT OR IGNORE INTO archive VALUES(?,?,?,?,?,?,?,?,?,?)',(ident,project,kind,body,source,version,'pending',now,now+ttl if ttl else None,digest))
            if cur.rowcount:
                self.db.execute('INSERT INTO archive_search VALUES(?,?)',(ident,body))
                return ident
            return self.db.execute('SELECT id FROM archive WHERE project=? AND kind=? AND digest=? AND source=? AND version=?',(project,kind,digest,source,version)).fetchone()[0]
    def review(self, project, ident, *, approved, reviewer):
        # Trusted controller only; not exposed as an agent tool.
        if reviewer!='owner' or type(approved) is not bool: raise PermissionError('Owner review required')
        with self.db:
            return bool(self.db.execute('UPDATE archive SET status=? WHERE project=? AND id=? AND status=?',('approved' if approved else 'rejected',project,ident,'pending')).rowcount)
    def search(self, project, query, kind=None, limit=10, include_pending=False):
        words=re.findall(r'[^\W_]+',query, re.UNICODE)[:20]
        if not words: return []
        if kind is not None and kind not in KINDS: raise ValueError('Invalid kind')
        match=' OR '.join('"'+w+'"' for w in words)
        sql='SELECT a.* FROM archive_search JOIN archive a ON a.id=archive_search.id WHERE archive_search MATCH ? AND a.project=? AND (a.expires IS NULL OR a.expires>?)'
        args=[match,project,time.time()]
        sql+=' AND a.status IN (\'approved\',\'pending\')' if include_pending else " AND a.status='approved'"
        if kind: sql+=' AND a.kind=?'; args.append(kind)
        return [dict(r) for r in self.db.execute(sql+' ORDER BY bm25(archive_search) LIMIT ?',args+[max(1,min(50,int(limit)))])]
    def delete(self, project, ident):
        with self.db:
            if self.db.execute('DELETE FROM archive WHERE project=? AND id=?',(project,ident)).rowcount:
                self.db.execute('DELETE FROM archive_search WHERE id=?',(ident,)); return True
        return False
    def close(self): self.db.close()
