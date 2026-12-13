"""Read-only departmental discovery with observed, not invented, star history."""
import sqlite3, time, re, urllib.parse
from contextlib import closing
from tom_scout import Scout

TOPICS={'capital':('financial trading agent','backtesting Bloomberg API'), 'bobo':('game development agent','game engine skills'), 'media':('video generation','video understanding'), 'digital':('digital product automation','design generation'), 'commerce':('ecommerce automation','product research'), 'scout':('AI agent skills','MCP tools')}
REGIONS=[('china','开源'),('china','人工智能'),('china','模型'),('china','智能体'),('china','工具'),('asia','オープンソース'),('asia','오픈소스'),('asia','open source Asia'),('global','open source'),('global','AI')]
class Radar:
    def __init__(self,path,transport=None,clock=time.time):
        self.path,self.fetch,self.clock=path,transport or Scout.fetch,clock
        with closing(sqlite3.connect(path)) as c,c:
            c.execute('CREATE TABLE IF NOT EXISTS radar_samples(department TEXT,name TEXT,observed INTEGER,stars INTEGER,revision TEXT,PRIMARY KEY(department,name,observed))')
    def scan(self,department,approved=False):
        if approved is not True: raise PermissionError('Ağ onayı gerekli')
        if department not in TOPICS: raise ValueError('Departman')
        now=int(self.clock()); found={}; errors=[]
        for i,(region,term) in enumerate(REGIONS):
            topic=TOPICS[department][i%2]
            q=topic+' '+term+' is:public'
            url='https://api.github.com/search/repositories?'+urllib.parse.urlencode({'q':q,'sort':'updated','order':'desc','per_page':5})
            try:
                for row in self.fetch(url)['items'][:5]:
                    name=row.get('full_name'); stars=row.get('stargazers_count')
                    if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',name) or any(p in ('.','..') for p in name.split('/')) or type(stars) is not int or stars<0: continue
                    if name in found: continue
                    revision=str(row.get('pushed_at') or '')[:100]
                    license=row.get('license'); license=license.get('spdx_id') if isinstance(license,dict) else None
                    with closing(sqlite3.connect(self.path)) as c,c:
                        previous=c.execute('SELECT revision FROM radar_samples WHERE department=? AND name=? AND observed<? ORDER BY observed DESC LIMIT 1',(department,name,now)).fetchone()
                        c.execute('INSERT OR IGNORE INTO radar_samples VALUES(?,?,?,?,?)',(department,name,now,stars,revision))
                        actual=c.execute('SELECT stars FROM radar_samples WHERE department=? AND name=? AND observed=?',(department,name,now)).fetchone()[0]
                        changes={}
                        for days in (1,3,7):
                            target=now-days*86400
                            old=c.execute('SELECT stars,observed FROM radar_samples WHERE department=? AND name=? AND observed BETWEEN ? AND ? ORDER BY ABS(observed-?) LIMIT 1',(department,name,target-10800,target+10800,target)).fetchone()
                            changes[str(days)]=None if old is None else {'delta':actual-old[0],'elapsed_hours':round((now-old[1])/3600,2)}
                    found[name]={'name':name,'url':'https://github.com/'+name,'stars':actual,'changes':changes,'search_region':region,'origin':'unknown','license_hint':license,'revision_changed':bool(previous and previous[0]!=revision),'early_candidate':actual<500,'description':str(row.get('description') or '')[:500],'checks':dict.fromkeys(('security','license','cost','hardware'),'unknown'),'status':'needs_review'}
            except Exception as e: errors.append({'region':region,'error':type(e).__name__})
        candidates=sorted(found.values(),key=lambda x:(x['changes']['1'] is not None,(x['changes']['1'] or {}).get('delta',0),x['early_candidate']),reverse=True)
        return {'department':department,'observed':now,'candidates':candidates,'errors':errors,'status':'partial' if errors and candidates else 'needs_review' if errors or not candidates else 'collected'}
    @staticmethod
    def report(result):
        lines=['TOM Scout — '+result['department'],f"Durum: {result['status']} | Aday: {len(result['candidates'])} | Hata: {len(result['errors'])}"]
        for x in result['candidates']:
            trend=' / '.join(f"{d}g: "+('veri yok' if v is None else f"{v['delta']:+d} ({v['elapsed_hours']} saat)") for d,v in x['changes'].items())
            lines.append(f"{x['name']} | {x['stars']} yıldız | {trend} | Lisans ipucu: {x['license_hint'] or 'bilinmiyor'} | Köken doğrulanmadı | Forge incelemesi gerekli | {x['url']}")
        return '\n'.join(lines)
