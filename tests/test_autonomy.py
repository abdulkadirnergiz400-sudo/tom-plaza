import tempfile, unittest
from tom_nexus import Nexus
from tom_autonomy import Autonomy
from tom_activation import Activation
from types import SimpleNamespace
class Gateway:
    def __init__(self,*a): pass
    def complete(self,*a,**k): return SimpleNamespace(text='Taslak')
class TestAutonomy(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.a=Autonomy(Activation(Nexus(self.tmp.name,1),gateway_factory=Gateway))
    def test_flow(self):
        m=self.a.create(1,'ürün',[('digital','fikir'),('commerce','analiz')]); self.a.approve(1,m)
        r=self.a.run(1,m,network_approved=True,key='test'); self.assertEqual(r['state'],'draft_ready'); self.assertEqual(len(r['steps']),2)
        with self.assertRaises(PermissionError): self.a.run(1,m,network_approved=True,key='test')
    def test_approval(self):
        m=self.a.create(1,'ürün',[('digital','fikir')])
        with self.assertRaises(PermissionError): self.a.run(1,m,network_approved=True)
        with self.assertRaises(PermissionError): self.a.approve(2,m)
    def test_network(self):
        m=self.a.create(1,'ürün',[('digital','fikir')]); self.a.approve(1,m)
        with self.assertRaises(PermissionError): self.a.run(1,m)
        self.assertEqual(self.a.status(1,m)['state'],'approved')
    def test_bound(self):
        with self.assertRaises(ValueError): self.a.create(1,'x',[('digital','x')]*4)
    def test_tick(self):
        self.a.ops.schedule(1,'scout','repo',10); self.assertEqual(self.a.tick(1,10),1); self.assertEqual(self.a.tick(1,10),0)
