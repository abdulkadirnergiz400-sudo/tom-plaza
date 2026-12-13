import unittest,tempfile, pathlib, json
from types import SimpleNamespace
from tom_runtime import Runtime
class Fake:
    def __init__(self,fail=False): self.n=0; self.fail=fail
    def complete(self,*a,**k):
        self.n+=1
        if self.n==1: return SimpleNamespace(text=json.dumps([{'rol':'analiz','görev':'incele','bağımlılıklar':[]},{'rol':'denetim','görev':'raporla','bağımlılıklar':[0]}]))
        if self.fail and self.n==3: raise RuntimeError('test')
        return SimpleNamespace(text='Türkçe sonuç')
class Tests(unittest.TestCase):
    def setUp(self): self.tmp=tempfile.TemporaryDirectory(); self.path=pathlib.Path(self.tmp.name)/'q.db'; self.r=Runtime(self.path); self.id=self.r.add('Ürün fikri')
    def tearDown(self): self.tmp.cleanup()
    def test_approval(self):
        with self.assertRaises(PermissionError): self.r.plan(self.id,Fake())
        self.assertEqual(self.r.get(self.id)['calls'],0)
    def test_persist(self):
        f=Fake(); self.r.plan(self.id,f,True); r=Runtime(self.path); self.assertEqual(len(r.run(self.id,f,True)),2); self.assertEqual(r.get(self.id)['calls'],3)
    def test_failure(self):
        f=Fake(True); self.r.plan(self.id,f,True)
        with self.assertRaises(RuntimeError): self.r.run(self.id,f,True)
        self.assertEqual(len(json.loads(self.r.get(self.id)['results'])),1); self.assertEqual(self.r.get(self.id)['state'],'BAŞARISIZ')
    def test_cancel(self): self.assertTrue(self.r.cancel(self.id)); self.assertFalse(self.r.cancel(self.id))
    def test_duplicate(self):
        self.r.plan(self.id,Fake(),True)
        with self.assertRaises(RuntimeError): self.r.plan(self.id,Fake(),True)
    def test_save_rejects_unknown_fields(self):
        before=self.r.get(self.id)
        with self.assertRaises(ValueError): self.r.save(self.id, calls=99)
        with self.assertRaises(ValueError): self.r.save(self.id)
        self.assertEqual(self.r.get(self.id),before)
if __name__=='__main__': unittest.main()
