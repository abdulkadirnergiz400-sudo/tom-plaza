"""Local reference intake and rights-gated creative briefs; no scraping or publishing."""
import hashlib, json, math, sqlite3, shutil, time
import subprocess  # nosec B404 - local media probe
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

HOSTS={'youtube':{'youtube.com','www.youtube.com','youtu.be'},'instagram':{'instagram.com','www.instagram.com'},'tiktok':{'tiktok.com','www.tiktok.com','vm.tiktok.com'},'facebook':{'facebook.com','www.facebook.com','fb.watch'}}
FIELDS=('hook','emotion','camera','editing','story','audio')
class Social:
    def __init__(self,db,archive):
        self.db=db; self.archive=Path(archive).resolve(); self.archive.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(db)) as c,c:
            c.execute('CREATE TABLE IF NOT EXISTS social_refs(id TEXT, project TEXT, data TEXT, PRIMARY KEY(project,id))')
    def ingest(self,project,platform,url,file,rights='unknown',permission_note=''):
        if not project or len(project)>80 or platform not in HOSTS: raise ValueError('Proje/platform')
        u=urlsplit(url)
        if u.scheme!='https' or u.netloc not in HOSTS[platform]: raise ValueError('Kaynak adresi')
        if rights not in ('unknown','owned','licensed','denied'): raise ValueError('Hak durumu')
        if rights in ('owned','licensed') and not permission_note.strip(): raise ValueError('Hak dayanağı gerekli')
        p=Path(file)
        if not p.is_file() or p.stat().st_size>250*1024**2 or p.suffix.lower() not in ('.mp4','.mov','.webm'): raise ValueError('Yerel video gerekli; üst sınır 250 MiB')
        probe=shutil.which('ffprobe')
        if not probe: raise RuntimeError('ffprobe gerekli')
        raw=subprocess.run([str(Path(probe).resolve()),'-v','error','-protocol_whitelist','file','-show_entries','format=duration:stream=codec_type,width,height','-of','json',str(p.resolve())],capture_output=True,timeout=20,check=True,shell=False)  # nosec B603 - fixed ffprobe options and absolute local file
        info=json.loads(raw.stdout); duration=float(info['format']['duration']); video=next((s for s in info['streams'] if s['codec_type']=='video'),None)
        if not video or not math.isfinite(duration) or not 0<duration<=600: raise ValueError('Geçerli video gerekli; en fazla 10 dakika')
        content=p.read_bytes(); ident=hashlib.sha256(content).hexdigest(); dest=self.archive/(ident+p.suffix.lower()); dest.write_bytes(content)
        data={'platform':platform,'url':url,'file':dest.name,'duration':duration,'width':video.get('width'),'height':video.get('height'),'rights':rights,'permission_note':permission_note,'observed':time.time(),'analysis':None}
        with closing(sqlite3.connect(self.db)) as c,c:
            c.execute('INSERT OR IGNORE INTO social_refs VALUES(?,?,?)',(ident,project,json.dumps(data,ensure_ascii=False)))
        return ident
    def get(self,project,ident):
        with closing(sqlite3.connect(self.db)) as c:
            row=c.execute('SELECT data FROM social_refs WHERE project=? AND id=?',(project,ident)).fetchone()
        if not row: raise KeyError('Referans yok')
        return json.loads(row[0])
    def analyze(self,project,ident,notes,scenes):
        data=self.get(project,ident)
        if set(notes)!=set(FIELDS) or any(not isinstance(v,str) or not v.strip() for v in notes.values()): raise ValueError('Analiz alanları eksik')
        if not scenes: raise ValueError('Sahne gerekli')
        for s in scenes:
            if not 0<=s['start']<s['end']<=data['duration'] or not s['description'].strip(): raise ValueError('Sahne aralığı')
        data['analysis']={'notes':notes,'scenes':scenes,'provenance':'operator_supplied_unverified'}
        with closing(sqlite3.connect(self.db)) as c,c:
            c.execute('UPDATE social_refs SET data=? WHERE project=? AND id=?',(json.dumps(data,ensure_ascii=False),project,ident))
    def brief(self,project,ident):
        data=self.get(project,ident); p=self.archive/data['file']
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=ident: raise ValueError('Referans eksik/değişmiş')
        if data['rights'] not in ('owned','licensed') or not data['analysis']: raise PermissionError('Hak beyanı ve analiz gerekli')
        return {'reference':ident,'source':data['url'],'analysis':data['analysis'],'status':'needs_human_review','direction':'Özgün yetişkin çift karakterleri; yeni senaryo, çekim ve ses. Kaynağı birebir kopyalama.','publish_allowed':False}
