"""Read-only research foundation. External text is untrusted data."""
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
import hashlib, json, sqlite3, urllib.request, urllib.parse
from contextlib import closing

@dataclass(frozen=True)
class TaskSpec:
    query: str
    project: str = 'default'
    network_approved: bool = False
    max_tools: int = 2
    def __post_init__(self):
        if not isinstance(self.query,str) or not 1<=len(self.query.strip())<=300: raise ValueError('Sorgu sınırı')
        if not isinstance(self.project,str) or not 1<=len(self.project)<=80: raise ValueError('Proje sınırı')
        if type(self.max_tools) is not int or not 1<=self.max_tools<=3: raise ValueError('Araç bütçesi')

@dataclass(frozen=True)
class Evidence:
    url: str
    text: str
    retrieved: str
    @property
    def id(self):
        return hashlib.sha256(json.dumps([self.url,self.text],ensure_ascii=False).encode()).hexdigest()

@dataclass(frozen=True)
class CheckResult:
    status: str
    reason: str

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

class Research:
    def __init__(self,path,transport=None):
        self.path=path; self.transport=transport or self.fetch
        with closing(sqlite3.connect(path)) as c,c:
            c.execute('PRAGMA journal_mode=WAL')
            c.execute('CREATE TABLE IF NOT EXISTS evidence(project TEXT,id TEXT,url TEXT,body TEXT,retrieved TEXT,PRIMARY KEY(project,id))')
    @staticmethod
    def fetch(url):
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
        with opener.open(urllib.request.Request(url,headers={'User-Agent':'TOM-Research/0.1','Accept':'application/json'}),timeout=15) as r:
            data=r.read(1000001)
            if len(data)>1000000: raise ValueError('Yanıt sınırı')
            return json.loads(data)
    def run(self,task,tools=('github','crossref')):
        if task.network_approved is not True: raise PermissionError('Ağ onayı gerekli')
        if len(tools)>task.max_tools or len(set(tools))!=len(tools) or any(t not in ('github','crossref') for t in tools): raise ValueError('Araç izni/bütçesi')
        out=[]; errors=[]
        for tool in tools:
            try:
                q=urllib.parse.urlencode({'q':task.query,'per_page':5} if tool=='github' else {'query':task.query,'rows':5})
                data=self.transport(('https://api.github.com/search/repositories?' if tool=='github' else 'https://api.crossref.org/works?')+q)
                rows=data['items'] if tool=='github' else data['message']['items']
                for row in rows[:5]:
                    url=row.get('html_url') if tool=='github' else row.get('URL')
                    if not isinstance(url,str) or urllib.parse.urlsplit(url).scheme!='https': continue
                    fields=('full_name','description','license','pushed_at','stargazers_count') if tool=='github' else ('title','publisher','DOI','published')
                    body=json.dumps({k:row.get(k) for k in fields},ensure_ascii=False)[:4000]
                    e=Evidence(url,body,datetime.now(timezone.utc).isoformat()); out.append(e)
                    with closing(sqlite3.connect(self.path)) as c,c:
                        c.execute('INSERT OR IGNORE INTO evidence VALUES(?,?,?,?,?)',(task.project,e.id,e.url,e.text,e.retrieved))
            except Exception as exc: errors.append((tool,type(exc).__name__))
        return {'status':'partial' if out and errors else 'needs_review' if errors or not out else 'collected','evidence':[dict(asdict(e),id=e.id) for e in out],'errors':errors}
    def check_quote(self,project,evidence_id,quote):
        with closing(sqlite3.connect(self.path)) as c:
            row=c.execute('SELECT body FROM evidence WHERE project=? AND id=?',(project,evidence_id)).fetchone()
        if not row or not isinstance(quote,str) or not quote.strip() or quote not in row[0]: return CheckResult('fail','Kaynak veya alıntı bulunamadı')
        return CheckResult('unknown','Alıntı mevcut; iddiayı desteklediği henüz doğrulanmadı')
