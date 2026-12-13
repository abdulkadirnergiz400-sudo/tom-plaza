"""Local, versioned game design archive; never executes game code."""
import sqlite3, json, hashlib
from contextlib import closing
from pathlib import Path

CANON = {'title':'Yitik Bobo: Bir Yıldızın Doğuşu','chapter1':'Yaşamsız gezegende kimliğini ve yıldız ışığını yeniden kazanır; kostümler açılır.','chapter2':'Uçma yeteneğini kazanır.','initial_appearance':'Altın sarısı yıldız ışığı','status':'design'}
class GameArchive:
    def __init__(self,path):
        self.path=Path(path); self.path.parent.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS revisions (id INTEGER PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL, body TEXT NOT NULL, digest TEXT NOT NULL, UNIQUE(kind,name,digest))')
    def save(self,kind,name,body):
        if kind not in ('story','chapter','character','skin','mechanic','test','release'): raise ValueError('Geçersiz kategori')
        if not isinstance(name,str) or not name.strip() or len(name)>120 or not isinstance(body,dict): raise ValueError('Geçersiz kayıt')
        raw=json.dumps(body,ensure_ascii=False,sort_keys=True,allow_nan=False)
        if len(raw)>100000: raise ValueError('Kayıt çok büyük')
        digest=hashlib.sha256(raw.encode()).hexdigest()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('INSERT OR IGNORE INTO revisions(kind,name,body,digest) VALUES(?,?,?,?)',(kind,name,raw,digest))
            return db.execute('SELECT id FROM revisions WHERE kind=? AND name=? AND digest=?',(kind,name,digest)).fetchone()[0]
    def history(self,kind,name):
        with closing(sqlite3.connect(self.path)) as db:
            return [{'id':i,'body':json.loads(b),'digest':d} for i,b,d in db.execute('SELECT id,body,digest FROM revisions WHERE kind=? AND name=? ORDER BY id',(kind,name))]
    def restore(self,kind,name,revision):
        # Return a prior design snapshot; no destructive changes.
        for item in self.history(kind,name):
            if item['id']==revision: return item['body']
        raise KeyError(revision)
    def seed(self):
        return self.save('story','Bobo',CANON)
