"""Read-only Scout. Discovery never grants execution permissions."""
import json, sqlite3, re, urllib.parse, urllib.request
from contextlib import closing
from datetime import datetime, timezone
from tom_research import NoRedirect

class Scout:
    @staticmethod
    def candidate_name(name):
        return (isinstance(name,str) and bool(re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',name))
                and all(p not in ('.','..') for p in name.split('/')))

    def __init__(self, path, transport=None):
        self.path=path; self.transport=transport or self.fetch
        with closing(sqlite3.connect(path)) as c,c:
            c.execute('PRAGMA journal_mode=WAL')
            c.execute('CREATE TABLE IF NOT EXISTS skills (project TEXT, source TEXT, name TEXT, metadata TEXT, first_seen TEXT, last_seen TEXT, status TEXT, PRIMARY KEY(project,source,name))')
    @staticmethod
    def fetch(url):
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
        with opener.open(urllib.request.Request(url,headers={'User-Agent':'TOM-Scout/0.1','Accept':'application/json'}),timeout=15) as r:
            raw=r.read(1000001)
            if len(raw)>1000000: raise ValueError('response limit')
            return json.loads(raw)
    def discover(self, query, project='default', approved=False, sources=('github','huggingface')):
        if approved is not True: raise PermissionError('Ağ onayı gerekli')
        if not isinstance(query,str) or not 1<=len(query.strip())<=200 or not isinstance(project,str) or not 1<=len(project)<=80: raise ValueError('invalid scope')
        if not sources or len(sources)>2 or len(set(sources))!=len(sources) or any(s not in ('github','huggingface') for s in sources): raise ValueError('invalid sources')
        found=[]; errors=[]
        for source in sources:
            try:
                url=('https://api.github.com/search/repositories?'+urllib.parse.urlencode({'q':query+' is:public','per_page':5}) if source=='github' else 'https://huggingface.co/api/models?'+urllib.parse.urlencode({'search':query,'limit':5}))
                data=self.transport(url); rows=data['items'] if source=='github' else data
                for row in rows[:5]:
                    name=row.get('full_name') if source=='github' else row.get('id')
                    if not self.candidate_name(name): continue
                    lic=row.get('license'); lic=lic.get('spdx_id') if isinstance(lic,dict) else None
                    meta={'url':('https://github.com/' if source=='github' else 'https://huggingface.co/')+name,'license_hint':lic,'description':str(row.get('description') or '')[:1000],'revision_hint':str(row.get('pushed_at') or row.get('sha') or '')[:100],'checks':{'security':'unknown','hardware':'unknown','cost':'unknown','license':'unknown'},'skill_verified':False}
                    now=datetime.now(timezone.utc).isoformat()
                    with closing(sqlite3.connect(self.path)) as c,c:
                        old=c.execute('SELECT metadata,status FROM skills WHERE project=? AND source=? AND name=?',(project,source,name)).fetchone()
                        changed=bool(old and json.loads(old[0])!=meta)
                        c.execute('INSERT INTO skills VALUES(?,?,?,?,?,?,?) ON CONFLICT(project,source,name) DO UPDATE SET metadata=excluded.metadata,last_seen=excluded.last_seen,status=CASE WHEN skills.metadata!=excluded.metadata THEN \'needs_review\' ELSE skills.status END',(project,source,name,json.dumps(meta,sort_keys=True),now,now,'discovered'))
                    found.append({'source':source,'name':name,'new':old is None,'changed':changed,**meta})
            except Exception as exc: errors.append({'source':source,'error':type(exc).__name__})
        return {'candidates':found,'errors':errors,'status':'partial' if errors and found else 'needs_review' if errors or not found else 'collected'}
    def registry(self,project='default'):
        with closing(sqlite3.connect(self.path)) as c:
            return [{'source':s,'name':n,'status':st,**json.loads(m)} for s,n,m,st in c.execute('SELECT source,name,metadata,status FROM skills WHERE project=? ORDER BY name',(project,))]
