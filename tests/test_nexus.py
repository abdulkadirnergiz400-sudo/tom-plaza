import unittest,tempfile
from tom_nexus import Nexus
class TestNexus(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.n=Nexus(self.tmp.name,1); self.n.register(1,'worker','digital','echo'); self.n.bind_builtin('echo',lambda g:{'goal':g})
    def task(self,d='digital'):
        t=self.n.ops.submit(1,d,'test'); self.n.ops.decide(1,t,True); return t
    def test_auth(self):
        with self.assertRaises(PermissionError): self.n.staff(2)
    def test_candidate(self):
        with self.assertRaises(PermissionError): self.n.run(1,self.task(),'worker')
    def test_execute_once(self):
        self.n.activate(1,'worker'); t=self.task(); self.assertEqual(self.n.run(1,t,'worker')['state'],'completed')
        with self.assertRaises(PermissionError): self.n.run(1,t,'worker')
    def test_scope(self):
        self.n.activate(1,'worker')
        with self.assertRaises(PermissionError): self.n.run(1,self.task('media'),'worker')
    def test_pending(self):
        self.n.activate(1,'worker')
        with self.assertRaises(PermissionError): self.n.run(1,self.n.ops.submit(1,'digital','test'),'worker')
    def test_failure(self):
        self.n.activate(1,'worker'); self.n.bind_builtin('echo',lambda g:1/0)
        self.assertEqual(self.n.run(1,self.task(),'worker')['state'],'failed')
    def test_resources(self): self.assertEqual(self.n.resources(1)['parallel_jobs'],1)
