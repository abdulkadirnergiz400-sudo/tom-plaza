import unittest,tempfile
from tom_ceo import CEO
class CEOTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.c=CEO(self.tmp.name,1)
    def test_routing(self):
        self.assertEqual(self.c.suggest(1,'Bloomberg trading')['departments'],['capital'])
        self.assertTrue(self.c.suggest(1,'Bobo video')['needs_selection'])
    def test_auth(self):
        with self.assertRaises(PermissionError): self.c.assign(2,'test',['bobo'])
    def test_assign(self):
        ids=self.c.assign(1,'ortak görev',['ede','academy']); self.assertEqual(len(ids),2)
        self.assertTrue(all(x[3]=='pending' for x in self.c.status(1)['operations']['tasks']))
    def test_atomic_validation(self):
        with self.assertRaises(ValueError): self.c.assign(1,'test',['ede','bad'])
        self.assertFalse(self.c.status(1)['operations']['tasks'])
    def test_brand(self):
        self.c.initialize(1); self.c.initialize(1)
        self.assertEqual(len(self.c.context(1,'ede','Maraş')),1)
        self.assertFalse(self.c.context(1,'bobo','Maraş'))
