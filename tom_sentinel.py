"""Owner-only Telegram polling; remote approvals never grant network execution."""
import json, re, time, sqlite3, urllib.request
from contextlib import closing
from tom_connect import Operations

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

class Telegram:
    def __init__(self,token):
        if not re.fullmatch(r'[0-9]{5,20}:[A-Za-z0-9_-]{20,100}',token): raise ValueError('Bot anahtarı geçersiz')
        self.base='https://api.telegram.org/bot'+token+'/'
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    def call(self,method,data):
        if method not in ('getUpdates','sendMessage'): raise ValueError('Yöntem')
        try:
            req=urllib.request.Request(self.base+method,json.dumps(data).encode(),{'Content-Type':'application/json'})
            with self.opener.open(req,timeout=30) as r: raw=r.read(1048577)
            if len(raw)>1048576: raise ValueError('Boyut')
            result=json.loads(raw)
            if result.get('ok') is not True: raise ValueError('Telegram')
            return result['result']
        except Exception: raise RuntimeError('Telegram bağlantısı başarısız') from None

class Sentinel:
    def __init__(self,ops,transport,telegram_owner=None):
        self.ops,self.transport=ops,transport
        self.telegram_owner=ops.owner if telegram_owner is None else telegram_owner
        if type(self.telegram_owner) is not int or self.telegram_owner<=0: raise ValueError("Telegram owner")
        with closing(ops.db()) as c,c:
            c.execute('CREATE TABLE IF NOT EXISTS telegram_cursor(owner INTEGER PRIMARY KEY, offset INTEGER NOT NULL)')
    def offset(self):
        with closing(self.ops.db()) as c:
            row=c.execute('SELECT offset FROM telegram_cursor WHERE owner=?',(self.telegram_owner,)).fetchone()
            return row[0] if row else 0
    def handle(self,update):
        uid=update.get('update_id'); m=update.get('message',{})
        if type(uid) is not int or uid<0: return None
        # Atomic cursor and command mutation. Replies are best effort, not replayed.
        with closing(self.ops.db()) as c,c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT offset FROM telegram_cursor WHERE owner=?',(self.telegram_owner,)).fetchone()
            if row and uid<row[0]: return None
            c.execute('INSERT OR REPLACE INTO telegram_cursor VALUES(?,?)',(self.telegram_owner,uid+1))
            chat=m.get('chat',{}); sender=m.get('from',{})
            if chat.get('type')!='private' or chat.get('id')!=self.telegram_owner or sender.get('id')!=self.telegram_owner: return None
            msg=m.get('text',''); parts=msg.split(' ',2)
            if msg=='/durum':
                rows=c.execute('SELECT id,department,state FROM inbox ORDER BY id DESC LIMIT 15').fetchall()
                return '\n'.join(f'{i}: {d} — {s}' for i,d,s in rows) or 'Görev yok.'
            if len(parts)==3 and parts[0]=='/gorev':
                try: self.ops.check(parts[1],parts[2])
                except ValueError: return 'Geçersiz görev.'
                i=c.execute('INSERT INTO inbox(department,goal,due) VALUES(?,?,?)',(parts[1],parts[2],int(time.time()))).lastrowid
                return f'Görev {i} kaydedildi. Onay bekliyor.'
            if len(parts)==2 and parts[0] in ('/onay','/ret') and re.fullmatch(r'[0-9]{1,18}',parts[1]):
                n=c.execute("UPDATE inbox SET state=? WHERE id=? AND state='pending'",('approved' if parts[0]=='/onay' else 'rejected',int(parts[1]))).rowcount
                return 'Karar kaydedildi; otomatik ağ erişimi verilmedi.' if n else 'Bekleyen görev bulunamadı.'
            return '/durum | /gorev digital hedef | /onay ID | /ret ID'
    def tick(self):
        queued=self.ops.tick()
        updates=self.transport.call('getUpdates',{'offset':self.offset(),'timeout':10,'limit':20,'allowed_updates':['message']})
        for update in sorted(updates,key=lambda x:x.get('update_id',-1)):
            reply=self.handle(update)
            if reply: self.transport.call('sendMessage',{'chat_id':self.telegram_owner,'text':reply[:3500]})
        return queued
    def run(self):
        while True:
            try: self.tick(); time.sleep(2)
            except RuntimeError: time.sleep(30)

if __name__=='__main__':
    import getpass, pathlib
    print('Telegram özel sohbet bağlantısı. Çıkmak için Ctrl+C.')
    owner=int(input('Telegram kullanıcı numaranız: '))
    token=getpass.getpass('Bot anahtarı: ')
    path=pathlib.Path.home()/'.tom_plaza'; path.mkdir(exist_ok=True)
    Sentinel(Operations(path/'operations.db',1),Telegram(token),telegram_owner=owner).run()
