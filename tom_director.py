"""Versioned fictional adult character identities and review-only production plans."""
import sqlite3,json,hashlib,math
from contextlib import closing
from tom_vision2 import director_draft

def clean(value,limit=2000):
    if not isinstance(value,str) or not value.strip() or len(value)>limit: raise ValueError('Geçersiz metin')
    return value.strip()

class Director:
    def __init__(self,db):
        self.db=db
        with closing(sqlite3.connect(db)) as c,c:
            c.execute('CREATE TABLE IF NOT EXISTS characters(project TEXT, name TEXT, version INTEGER, data TEXT, PRIMARY KEY(project,name,version))')
    def character(self,project,name,age,appearance,personality,wardrobe,approved=False):
        project=clean(project,80); name=clean(name,80)
        if approved is not True or type(age)!=int or not 18<=age<=100: raise ValueError('Onaylı yetişkin kurgu karakter gerekli')
        data={'name':name,'age':age,'appearance':clean(appearance),'personality':clean(personality),'wardrobe':clean(wardrobe),'fictional':True}
        with closing(sqlite3.connect(self.db)) as c,c:
            c.execute('BEGIN IMMEDIATE')
            version=c.execute('SELECT COALESCE(MAX(version),0)+1 FROM characters WHERE project=? AND name=?',(project,name)).fetchone()[0]
            c.execute('INSERT INTO characters VALUES(?,?,?,?)',(project,name,version,json.dumps(data,ensure_ascii=False)))
        return version
    def get(self,project,name,version):
        with closing(sqlite3.connect(self.db)) as c:
            row=c.execute('SELECT data FROM characters WHERE project=? AND name=? AND version=?',(project,name,version)).fetchone()
        if not row: raise KeyError('Karakter yok')
        return dict(json.loads(row[0]),version=version)
    def plan(self,social,project,ident,report,cast,scenes,hook):
        draft=director_draft(social,project,ident,report)
        if len(cast)!=2 or len({x[0] for x in cast})!=2: raise ValueError('İki ayrı karakter gerekli')
        characters=[self.get(project,*x) for x in cast]
        if not 1<=len(scenes)<=12: raise ValueError('Sahne sayısı')
        storyboard=[]; start=0
        for s in scenes:
            duration=s['duration']
            if type(duration) not in (int,float) or not math.isfinite(duration) or not 0<duration<=30 or start+duration>120: raise ValueError('Süre')
            item={k:clean(s[k]) for k in ('action','camera','dialogue','setting')}
            item.update(start=start,end=start+duration); start+=duration
            item['prompt']=json.dumps({'fictional_adult_cast':characters,'scene':{k:item[k] for k in ('action','camera','dialogue','setting')},'instruction':'Create original footage; do not reproduce reference footage or audio.'},ensure_ascii=False)
            storyboard.append(item)
        result={'project':project,'reference':draft['reference'],'cast':characters,'hook':clean(hook),'storyboard':storyboard,'duration':start,'status':'needs_human_review','publish_allowed':False,'originality_verified':False,'analysis_verified':False}
        result['plan_id']=hashlib.sha256(json.dumps(result,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        return result
