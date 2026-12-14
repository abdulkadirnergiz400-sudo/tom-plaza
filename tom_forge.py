"""Forge: local static review only; never executes candidate code."""
import hashlib, json, re, sqlite3
from contextlib import closing
from pathlib import Path

class Forge:
    def __init__(self, db):
        self.db=db
        with closing(sqlite3.connect(db)) as c,c:
            c.execute('CREATE TABLE IF NOT EXISTS forge_reviews(project TEXT, digest TEXT, report TEXT, PRIMARY KEY(project,digest))')
    def review(self, directory, project='default'):
        root=Path(directory)
        if root.is_symlink() or not root.is_dir(): raise ValueError('Invalid directory')
        entries={}
        for p in root.rglob('*'):
            if p.is_symlink(): raise ValueError('Symlink refused')
            if p.is_dir(): continue
            if not p.is_file(): raise ValueError('Special file refused')
            if len(entries)>=300: raise ValueError('File limit')
            with p.open('rb') as f: raw=f.read(1000001)
            entries[p.relative_to(root).as_posix()]=raw
            if len(raw)>1000000 or sum(map(len, entries.values()))>5000000:
                raise ValueError('Size limit')
        report=self.inspect_files(entries)
        with closing(sqlite3.connect(self.db)) as c,c: c.execute('INSERT OR REPLACE INTO forge_reviews VALUES(?,?,?)',(project,report['digest'],json.dumps(report)))
        return report

    @staticmethod
    def inspect_files(entries):
        """Apply the same static rules to an already captured snapshot."""
        files={}; flags=[]; total=0
        for name, raw in entries.items():
            if len(files)>=300: raise ValueError('File limit')
            total+=len(raw)
            if len(raw)>1000000 or total>5000000: raise ValueError('Size limit')
            files[name]=hashlib.sha256(raw).hexdigest()
            body=raw.decode('utf-8',errors='replace')
            if re.search(r'(?i)\b(subprocess|os\.system|eval\s*\(|exec\s*\(|curl\b|powershell\b|pickle\.loads)',body): flags.append(name)
        digest=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
        report={'digest':digest,'files':files,'flags':flags,'skills':[n for n in files if n.split('/')[-1].lower()=='skill.md'],'dependencies':[n for n in files if n.split('/')[-1] in ('requirements.txt','pyproject.toml','package.json','uv.lock','package-lock.json')],'licenses':[n for n in files if n.split('/')[-1].upper().startswith('LICENSE')],'status':'needs_review','checks':{'security':'unknown','license':'unknown','hardware':'unknown','cost':'unknown','sandbox':'not_run'}}
        return report
