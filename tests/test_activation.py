import tempfile, unittest
from types import SimpleNamespace
from tom_plaza import Desk
from tom_activation import Activation
class Fake:
    def __init__(self,options): pass
    def complete(self,model,messages,**kw): return SimpleNamespace(text='Test taslağı')
class TestActivation(unittest.TestCase):
    def test_flow(self):
        with tempfile.TemporaryDirectory() as p:
            d=Desk(p); a=Activation(d.nexus,gateway_factory=Fake); i=d.submit('Etsy taslak',['digital'])[0]
            with self.assertRaises(PermissionError): a.run(1,i,approved=True,key='test')
            d.decide(i,True)
            with self.assertRaises(PermissionError): a.run(1,i,key='test')
            r=a.run(1,i,approved=True,key='test'); self.assertEqual(r['state'],'completed'); self.assertEqual(a.result(1,i)['result']['text'],'Test taslağı')
            with self.assertRaises(PermissionError): a.run(1,i,approved=True,key='test')
    def test_scout(self):
        class Scout:
            def __init__(self,p): pass
            def discover(self,*args,**kw): return {'candidates':[{'name':'test/repo'}]}
        with tempfile.TemporaryDirectory() as p:
            d=Desk(p); a=Activation(d.nexus,scout_factory=Scout); i=d.submit('python',['scout'])[0]; d.decide(i,True); self.assertEqual(a.run(1,i,approved=True)['state'],'completed')
