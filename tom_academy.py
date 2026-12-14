"""Local source ingestion; extracted text is evidence, never executable instructions."""
import hashlib, io, zipfile, sqlite3, re
from pathlib import Path
from html.parser import HTMLParser
from contextlib import closing

DEPARTMENTS={'digital','commerce','capital','media','bobo','research','management','ogrenici_ede'}
MAX_BYTES=20*1024*1024
class TextHTML(HTMLParser):
    def __init__(self): super().__init__(); self.parts=[]; self.hidden=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style'): self.hidden+=1
    def handle_endtag(self,tag):
        if tag in ('script','style'): self.hidden=max(0,self.hidden-1)
    def handle_data(self,data):
        if not self.hidden: self.parts.append(data)

class Academy:
    @staticmethod
    def text_source(raw):
        """Decode bounded UTF-8 without indexing the original in a second DB."""
        if len(raw)>MAX_BYTES: raise ValueError('Size limit')
        return hashlib.sha256(raw).hexdigest(), raw.decode('utf-8')

    def __init__(self,path):
        Path(path).parent.mkdir(parents=True,exist_ok=True); self.path=path
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript('''CREATE TABLE IF NOT EXISTS books(project TEXT, id TEXT, title TEXT, department TEXT, PRIMARY KEY(project,id,department)); CREATE VIRTUAL TABLE IF NOT EXISTS passages USING fts5(project UNINDEXED, id UNINDEXED, department UNINDEXED, location UNINDEXED, body);''')
    def ingest(self,path,project,department,*,approved=False):
        if approved is not True: raise PermissionError('Owner approval required')
        if department not in DEPARTMENTS or not isinstance(project,str) or not project.strip(): raise ValueError('Invalid scope')
        p=Path(path)
        with p.open('rb') as f: raw=f.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES: raise ValueError('File too large')
        ident=hashlib.sha256(raw).hexdigest(); ext=p.suffix.lower(); sections=[]
        if ext in ('.txt', '.md'):
            ident,text=self.text_source(raw)
            sections=[('text',text)]
        elif ext=='.pdf':
            from pypdf import PdfReader
            reader=PdfReader(io.BytesIO(raw))
            if reader.is_encrypted or len(reader.pages)>500: raise ValueError('Unsupported PDF')
            sections=[(f'page {i+1}',page.extract_text() or '') for i,page in enumerate(reader.pages)]
        elif ext=='.epub':
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                infos=z.infolist()
                if len(infos)>1000 or sum(i.file_size for i in infos)>MAX_BYTES: raise ValueError('Archive too large')
                for i in infos:
                    if i.filename.lower().endswith(('.html','.xhtml','.htm')):
                        parser=TextHTML(); parser.feed(z.read(i).decode('utf-8')); sections.append((i.filename,' '.join(parser.parts)))
        else: raise ValueError('Unsupported format')
        if sum(len(t) for _,t in sections)>5_000_000: raise ValueError('Text too large')
        chunks=[(f'{loc}:{start}',t[start:start+1800]) for loc,t in sections for start in range(0,len(t),1500) if t[start:start+1800].strip()]
        if not chunks: raise ValueError('No extractable text')
        with closing(sqlite3.connect(self.path)) as db, db:
            cur=db.execute('INSERT OR IGNORE INTO books VALUES(?,?,?,?)',(project,ident,p.name,department))
            if cur.rowcount: db.executemany('INSERT INTO passages VALUES(?,?,?,?,?)',[(project,ident,department,loc,t) for loc,t in chunks])
        return ident
    def search(self,project,department,query):
        words=re.findall(r'[^\W_]+',query)[:20]
        if not words: return []
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory=sqlite3.Row
            return [dict(r) for r in db.execute('SELECT p.id,p.location,p.body,b.title FROM passages p JOIN books b ON p.project=b.project AND p.id=b.id AND p.department=b.department WHERE passages MATCH ? AND p.project=? AND p.department=? ORDER BY bm25(passages) LIMIT 10',(' OR '.join('"'+w+'"' for w in words),project,department))]
    def delete(self,project,department,ident):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('DELETE FROM passages WHERE project=? AND department=? AND id=?',(project,department,ident)); db.execute('DELETE FROM books WHERE project=? AND department=? AND id=?',(project,department,ident))
