import unittest,tempfile
from pathlib import Path
from tom_bobo import GameArchive
class BoboTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'game.db'; self.a=GameArchive(self.path)
    def test_canon(self):
        i=self.a.seed(); self.assertIn('kostümler',self.a.restore('story','Bobo',i)['chapter1']); self.assertIn('Uçma',self.a.restore('story','Bobo',i)['chapter2'])
    def test_versions(self):
        i=self.a.save('skin','Kral',{'v':1}); j=self.a.save('skin','Kral',{'v':2}); self.assertNotEqual(i,j); self.assertEqual(self.a.restore('skin','Kral',i),{'v':1})
    def test_dedup(self):
        self.assertEqual(self.a.seed(),self.a.seed()); self.assertEqual(len(self.a.history('story','Bobo')),1)
    def test_persistence(self):
        self.a.seed(); self.assertEqual(len(GameArchive(self.path).history('story','Bobo')),1)
    def test_invalid(self):
        with self.assertRaises(ValueError): self.a.save('exec','x',{})
        with self.assertRaises(KeyError): self.a.restore('story','Bobo',99)
