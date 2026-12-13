"""Local CEO coordination; routing suggestions are not execution authorization."""
from pathlib import Path
import unicodedata
from tom_connect import Operations, DEPARTMENTS
from tom_memory import Archive
from tom_bobo import GameArchive
from tom_academy import Academy
from tom_commerce import Commerce

KEYWORDS={'digital':('etsy','dijital ürün','planlayıcı','notion'), 'commerce':('dropshipping','tedarikçi','e-ticaret','1688'), 'capital':('trading','bloomberg','borsa','backtest'), 'bobo':('bobo','oyun'), 'scout':('repo','github','skill','model keşfi'), 'media':('video','içerik','sosyal medya'), 'academy':('kitap','e-kitap','eğitim'), 'ede':('öğrenici ede',)}
def normalize(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',s.casefold()) if not unicodedata.combining(c)).replace('ı','i')

class CEO:
    def __init__(self,root,owner):
        self.root=Path(root); self.root.mkdir(parents=True,exist_ok=True)
        self.ops=Operations(self.root/'operations.db',owner)
    def suggest(self,user,goal):
        self.ops.auth(user)
        if not isinstance(goal,str) or not 1<=len(goal.strip())<=1500: raise ValueError('Görev')
        g=normalize(goal)
        matches=[d for d,words in KEYWORDS.items() if any(normalize(w) in g for w in words)]
        return {'goal':goal,'departments':matches,'needs_selection':len(matches)!=1,'status':'suggestion'}
    def assign(self,user,goal,departments):
        self.ops.auth(user)
        if not isinstance(departments,list) or not departments or len(set(departments))!=len(departments): raise ValueError('Departman')
        for d in departments: self.ops.check(d,goal)
        # One transaction for all assignments.
        from contextlib import closing
        import time
        with closing(self.ops.db()) as c,c:
            return [c.execute('INSERT INTO inbox(department,goal,due) VALUES(?,?,?)',(d,goal,int(time.time()))).lastrowid for d in departments]
    def context(self,user,project,query):
        self.ops.auth(user)
        a=Archive(self.root/'archive.db')
        try: return a.search(project,query)
        finally: a.close()
    def status(self,user):
        return {'departments':dict(DEPARTMENTS),'operations':self.ops.briefing(user),'execution':'manual_approval_required'}
    def initialize(self,user):
        self.ops.auth(user)
        GameArchive(self.root/'bobo.db').seed()
        Academy(self.root/'academy.db')
        Commerce(self.root/'commerce.db')
        a=Archive(self.root/'archive.db')
        try:
            i=a.add('ede','corporate','Öğrenici Ede: bilim, kültür ve merak; Maraş kimliği, Türkiye geneli hedef kitle.','owner_brand_decision')
            a.review('ede',i,approved=True,reviewer='owner')
        finally: a.close()
