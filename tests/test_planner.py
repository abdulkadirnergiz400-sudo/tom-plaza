import unittest,json
from types import SimpleNamespace
from tom_planner import Planner,validate
class Fake:
    def complete(self,*a,**k): return SimpleNamespace(text=json.dumps([{'rol':'analiz','görev':'İncele','bağımlılıklar':[]},{'rol':'strateji','görev':'Sonuç','bağımlılıklar':[0]}]) if 'planlayıcı' in a[1][0]['content'] else 'Örnek çıktı')
class Tests(unittest.TestCase):
    def test_chain(self):
        p=Planner(Fake()); plan=p.plan('Ürün fikri'); self.assertEqual(len(p.execute('Ürün fikri',plan,True)),2); self.assertEqual(p.calls,3); self.assertRaises(RuntimeError,p.call,'a','b')
    def test_approval(self):
        p=Planner(Fake()); self.assertRaises(PermissionError,p.execute,'x',p.plan('x'))
    def test_invalid_dependency(self):
        self.assertRaises(ValueError,validate,json.dumps([{'rol':'analiz','görev':'x','bağımlılıklar':[0]}]))
    def test_invalid_role(self):
        self.assertRaises(ValueError,validate,json.dumps([{'rol':'shell','görev':'x','bağımlılıklar':[]}]))
if __name__=='__main__': unittest.main()
