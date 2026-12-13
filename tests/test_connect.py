import unittest,tempfile
from pathlib import Path
from tom_connect import Operations
class ConnectTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.o=Operations(Path(self.tmp.name)/'ops.db',123)
    def test_auth(self):
        with self.assertRaises(PermissionError): self.o.command(124,'/durum')
    def test_task(self):
        i=self.o.command(123,'/gorev bobo Hikaye'); self.assertTrue(self.o.command(123,f'/onay {i}')); self.assertFalse(self.o.decide(123,i,False))
    def test_schedule(self):
        self.o.schedule(123,'scout','Asya radar',100,3600); self.assertEqual(self.o.tick(10000),1); self.assertEqual(self.o.tick(10000),0); self.assertEqual(self.o.tick(10900),1)
    def test_once(self):
        self.o.schedule(123,'capital','Araştır',100); self.assertEqual(self.o.tick(100),1); self.assertEqual(self.o.tick(999),0)
    def test_alert(self):
        self.o.alert('scout','Yeni aday'); self.assertEqual(len(self.o.briefing(123)['alerts']),1)
    def test_invalid(self):
        with self.assertRaises(ValueError): self.o.schedule(123,'scout','x',100,1)
    def test_persistence(self):
        self.o.submit(123,'media','Video'); self.assertEqual(len(Operations(self.o.path,123).briefing(123)['tasks']),1)
