import unittest,tempfile
from pathlib import Path
from tom_connect import Operations
from tom_sentinel import Sentinel
class Fake:
    def __init__(self): self.updates=[]; self.sent=[]
    def call(self,m,d):
        if m=='getUpdates': return self.updates
        self.sent.append(d)
class TestSentinel(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.ops=Operations(Path(self.tmp.name)/'db',123); self.fake=Fake(); self.s=Sentinel(self.ops,self.fake)
    def update(self,i,text,owner=123,kind='private'):
        return {'update_id':i,'message':{'chat':{'id':owner,'type':kind},'from':{'id':owner},'text':text}}
    def test_owner(self):
        self.assertIsNone(self.s.handle(self.update(1,'/gorev digital test',999)))
        self.assertIsNone(self.s.handle(self.update(2,'/gorev digital test',kind='group')))
        self.assertEqual(self.ops.briefing(123)['tasks'],[])
    def test_duplicate(self):
        u=self.update(1,'/gorev digital test'); self.s.handle(u); self.assertIsNone(self.s.handle(u)); self.assertEqual(len(self.ops.briefing(123)['tasks']),1)
    def test_approval(self):
        self.s.handle(self.update(1,'/gorev digital test')); self.s.handle(self.update(2,'/onay 1')); self.assertEqual(self.ops.briefing(123)['tasks'][0][-1],'approved')
    def test_tick(self):
        self.ops.schedule(123,'scout','radar',0); self.fake.updates=[self.update(1,'/durum')]; self.assertEqual(self.s.tick(),1); self.assertEqual(len(self.fake.sent),1)
    def test_restart(self):
        self.s.handle(self.update(5,'/durum')); self.assertEqual(Sentinel(self.ops,self.fake).offset(),6)
