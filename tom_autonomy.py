"""Bounded, persistent mission execution using approved Activation tasks."""
import json
from contextlib import closing
from tom_connect import DEPARTMENTS

class Autonomy:
    def __init__(self, activation):
        self.a=activation; self.ops=activation.n.ops
        with closing(self.ops.db()) as c,c:
            c.executescript('''CREATE TABLE IF NOT EXISTS missions(id INTEGER PRIMARY KEY, goal TEXT, state TEXT DEFAULT 'pending');
            CREATE TABLE IF NOT EXISTS mission_steps(mission INTEGER, position INTEGER, task INTEGER UNIQUE, PRIMARY KEY(mission,position));''')
    def create(self,user,goal,steps):
        self.ops.auth(user)
        if not isinstance(goal,str) or not 1<=len(goal.strip())<=1500 or not isinstance(steps,list) or not 1<=len(steps)<=3: raise ValueError('Görev planı')
        for dep,text in steps: self.ops.check(dep,text)
        import time
        with closing(self.ops.db()) as c,c:
            mid=c.execute('INSERT INTO missions(goal) VALUES(?)',(goal,)).lastrowid
            for i,(dep,text) in enumerate(steps):
                task=c.execute('INSERT INTO inbox(department,goal,due) VALUES(?,?,?)',(dep,text,int(time.time()))).lastrowid
                c.execute('INSERT INTO mission_steps VALUES(?,?,?)',(mid,i,task))
            return mid
    def approve(self,user,mid):
        self.ops.auth(user)
        with closing(self.ops.db()) as c,c:
            c.execute('BEGIN IMMEDIATE')
            if not c.execute("SELECT 1 FROM missions WHERE id=? AND state='pending'",(mid,)).fetchone(): raise PermissionError('Plan beklemiyor')
            rows=c.execute('SELECT i.id,i.state FROM inbox i JOIN mission_steps s ON i.id=s.task WHERE s.mission=?',(mid,)).fetchall()
            if not rows or any(r[1]!='pending' for r in rows): raise PermissionError('Alt görev durumu değişmiş')
            for task,_ in rows: c.execute("UPDATE inbox SET state='approved' WHERE id=?",(task,))
            c.execute("UPDATE missions SET state='approved' WHERE id=?",(mid,))
    def status(self,user,mid):
        self.ops.auth(user)
        with closing(self.ops.db()) as c:
            row=c.execute('SELECT goal,state FROM missions WHERE id=?',(mid,)).fetchone()
            if not row: raise ValueError('Plan yok')
            steps=c.execute('SELECT i.id,i.department,i.goal,i.state FROM inbox i JOIN mission_steps s ON i.id=s.task WHERE s.mission=? ORDER BY s.position',(mid,)).fetchall()
        return {'goal':row[0],'state':row[1],'steps':[{'task':t,'department':d,'goal':g,'state':s,'output':self.a.result(user,t)} for t,d,g,s in steps]}
    def run(self,user,mid,*,network_approved=False,key='',use_books=False):
        self.ops.auth(user)
        if network_approved is not True: raise PermissionError('Ağ onayı gerekli')
        with closing(self.ops.db()) as c,c:
            if c.execute("UPDATE missions SET state='running' WHERE id=? AND state='approved'",(mid,)).rowcount!=1: raise PermissionError('Plan onaylı değil veya çalıştırılmış')
        state='needs_review'
        try:
            for step in self.status(user,mid)['steps']:
                r=self.a.run(user,step['task'],approved=True,key=key,use_books=use_books)
                if r['state']!='completed' or not r.get('result'): break
            else: state='draft_ready'
        finally:
            with closing(self.ops.db()) as c,c: c.execute('UPDATE missions SET state=? WHERE id=?',(state,mid))
        return self.status(user,mid)
    def tick(self,user,now=None):
        self.ops.auth(user)
        return self.ops.tick(now)
