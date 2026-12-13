"""Local operations ledger. No automatic execution or external transmission."""
import sqlite3, time, json
from contextlib import closing

DEPARTMENTS = {'digital':'TOM Digital','media':'TOM Media','commerce':'TOM Commerce','capital':'TOM Capital','bobo':'BOBO Game Studios','scout':'TOM Scout'}
DEPARTMENTS.update({'academy':'TOM Academy','ede':'Öğrenici Ede'})
class Operations:
    def __init__(self,path,owner):
        if type(owner) is not int or owner<=0: raise ValueError('owner')
        self.path,self.owner=path,owner
        with closing(self.db()) as c,c:
            c.execute('PRAGMA journal_mode=WAL')
            c.executescript('''CREATE TABLE IF NOT EXISTS schedules(id INTEGER PRIMARY KEY, department TEXT, goal TEXT, due INTEGER, interval_s INTEGER, enabled INTEGER DEFAULT 1);
            CREATE TABLE IF NOT EXISTS inbox(id INTEGER PRIMARY KEY, schedule_id INTEGER, due INTEGER, department TEXT, goal TEXT, state TEXT DEFAULT 'pending', UNIQUE(schedule_id,due));
            CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY, department TEXT, message TEXT, created INTEGER, seen INTEGER DEFAULT 0);''')
    def db(self):
        c=sqlite3.connect(self.path,timeout=10)
        c.execute("PRAGMA busy_timeout=10000")
        return c
    def auth(self,user):
        if type(user) is not int or user!=self.owner: raise PermissionError('Yetkisiz kullanıcı')
    def check(self,department,goal):
        if department not in DEPARTMENTS or not isinstance(goal,str) or not 1<=len(goal.strip())<=1500: raise ValueError('Görev')
    def schedule(self,user,department,goal,due,interval_s=0):
        self.auth(user); self.check(department,goal)
        if type(due) is not int or due<0 or type(interval_s) is not int or (interval_s!=0 and interval_s<3600): raise ValueError('Zaman')
        with closing(self.db()) as c,c:
            return c.execute('INSERT INTO schedules(department,goal,due,interval_s) VALUES(?,?,?,?)',(department,goal,due,interval_s)).lastrowid
    def tick(self,now=None):
        now=int(time.time()) if now is None else now
        with closing(self.db()) as c,c:
            c.execute('BEGIN IMMEDIATE'); count=0
            for i,d,g,due,interval in c.execute('SELECT id,department,goal,due,interval_s FROM schedules WHERE enabled=1 AND due<=? ORDER BY due LIMIT 100',(now,)).fetchall():
                count+=c.execute('INSERT OR IGNORE INTO inbox(schedule_id,due,department,goal) VALUES(?,?,?,?)',(i,due,d,g)).rowcount
                if interval: c.execute('UPDATE schedules SET due=? WHERE id=?',(due+((now-due)//interval+1)*interval,i))
                else: c.execute('UPDATE schedules SET enabled=0 WHERE id=?',(i,))
            return count
    def submit(self,user,department,goal):
        self.auth(user); self.check(department,goal)
        with closing(self.db()) as c,c:
            return c.execute('INSERT INTO inbox(department,goal,due) VALUES(?,?,?)',(department,goal,int(time.time()))).lastrowid
    def decide(self,user,id,approve):
        self.auth(user)
        if type(approve) is not bool: raise ValueError('Onay')
        with closing(self.db()) as c,c:
            return c.execute('UPDATE inbox SET state=? WHERE id=? AND state="pending"',('approved' if approve else 'rejected',id)).rowcount==1
    def alert(self,department,message):
        self.check(department,message)
        with closing(self.db()) as c,c: return c.execute('INSERT INTO alerts(department,message,created) VALUES(?,?,?)',(department,message,int(time.time()))).lastrowid
    def briefing(self,user):
        self.auth(user)
        with closing(self.db()) as c:
            return {'tasks':c.execute('SELECT id,department,goal,state FROM inbox ORDER BY id DESC LIMIT 30').fetchall(),'alerts':c.execute('SELECT id,department,message FROM alerts WHERE seen=0 ORDER BY id DESC LIMIT 30').fetchall()}
    def command(self,user,message):
        self.auth(user)
        if message=='/durum': return self.briefing(user)
        parts=message.split(' ',2)
        if len(parts)==3 and parts[0]=='/gorev': return self.submit(user,parts[1],parts[2])
        if len(parts)==2 and parts[0] in ('/onay','/ret') and parts[1].isdigit(): return self.decide(user,int(parts[1]),parts[0]=='/onay')
        raise ValueError('Bilinmeyen komut')
