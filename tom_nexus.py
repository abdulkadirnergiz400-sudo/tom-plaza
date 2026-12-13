"""Local execution registry. No downloaded code, network or shell execution."""
import sqlite3, json, re, shutil, os
from contextlib import closing
from pathlib import Path
from tom_connect import Operations, DEPARTMENTS

class Nexus:
    def __init__(self, root, owner):
        self.root=Path(root); self.root.mkdir(parents=True,exist_ok=True)
        self.ops=Operations(self.root/'operations.db',owner)
        self.handlers={}
        with closing(self.ops.db()) as c,c:
            c.executescript('''CREATE TABLE IF NOT EXISTS nexus_staff(id TEXT PRIMARY KEY, department TEXT, skill TEXT, state TEXT);
            CREATE TABLE IF NOT EXISTS nexus_runs(task INTEGER PRIMARY KEY, staff TEXT, state TEXT, result TEXT);
            CREATE TABLE IF NOT EXISTS nexus_lock(id INTEGER PRIMARY KEY CHECK(id=1), task INTEGER);''')
    def register(self,user,staff,department,skill):
        self.ops.auth(user)
        if not isinstance(staff,str) or not re.fullmatch(r'[a-z0-9_-]{1,64}',staff) or department not in DEPARTMENTS or not isinstance(skill,str) or not 1<=len(skill)<=100: raise ValueError('Personel')
        with closing(self.ops.db()) as c,c:
            c.execute('INSERT INTO nexus_staff VALUES(?,?,?,?)',(staff,department,skill,'candidate'))
    def activate(self,user,staff):
        self.ops.auth(user)
        with closing(self.ops.db()) as c,c:
            return c.execute("UPDATE nexus_staff SET state='ready' WHERE id=? AND state='candidate'",(staff,)).rowcount==1
    def bind_builtin(self,skill,handler):
        # Trusted application code only; never expose this method to chat or uploaded content.
        if not callable(handler): raise ValueError('Handler')
        self.handlers[skill]=handler
    def resources(self,user):
        self.ops.auth(user)
        return {'cpu_threads':os.cpu_count(),'disk_free_bytes':shutil.disk_usage(self.root).free,'ram_bytes':None,'vram_bytes':None,'parallel_jobs':1}
    def run(self,user,task,staff):
        self.ops.auth(user)
        with closing(self.ops.db()) as c,c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute("SELECT department,goal FROM inbox WHERE id=? AND state='approved'",(task,)).fetchone()
            person=c.execute("SELECT department,skill FROM nexus_staff WHERE id=? AND state='ready'",(staff,)).fetchone()
            if not row or not person or row[0]!=person[0] or person[1] not in self.handlers: raise PermissionError('Görev veya yetenek onaylı değil')
            if c.execute('SELECT 1 FROM nexus_lock').fetchone(): raise RuntimeError('Çalışan görev veya kesinti var')
            c.execute('INSERT INTO nexus_lock VALUES(1,?)',(task,))
            c.execute('INSERT INTO nexus_runs VALUES(?,?,?,NULL)',(task,staff,'running'))
            c.execute("UPDATE inbox SET state='running' WHERE id=?",(task,))
        try:
            result=self.handlers[person[1]](row[1]); payload=json.dumps(result,ensure_ascii=False,allow_nan=False)
            if len(payload.encode())>65536: raise ValueError('Çıktı sınırı')
            state='completed'
        except Exception as exc:
            state='failed'; payload=json.dumps({'error':type(exc).__name__})
        with closing(self.ops.db()) as c,c:
            c.execute('UPDATE nexus_runs SET state=?,result=? WHERE task=?',(state,payload,task))
            c.execute('UPDATE inbox SET state=? WHERE id=?',(state,task))
            c.execute('DELETE FROM nexus_lock WHERE task=?',(task,))
        return {'state':state,'result':json.loads(payload)}
    def staff(self,user):
        self.ops.auth(user)
        with closing(self.ops.db()) as c: return c.execute('SELECT * FROM nexus_staff ORDER BY id').fetchall()
