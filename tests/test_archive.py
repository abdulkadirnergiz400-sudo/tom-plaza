import unittest,tempfile,time
from pathlib import Path
from tom_memory import Archive
class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'archive.db'; self.a=Archive(self.path)
    def tearDown(self): self.a.close(); self.tmp.cleanup()
    def test_review(self):
        i=self.a.add('p','corporate','video trend','source'); self.assertEqual(self.a.search('p','video'),[])
        self.assertTrue(self.a.review('p',i,approved=True,reviewer='owner')); self.assertEqual(len(self.a.search('p','video')),1)
    def test_scope(self):
        i=self.a.add('p','skill','video','source'); self.assertFalse(self.a.review('q',i,approved=True,reviewer='owner')); self.assertEqual(self.a.search('q','video',include_pending=True),[])
    def test_dedup(self):
        self.assertEqual(self.a.add('p','skill','video','s'),self.a.add('p','skill','video','s'))
    def test_reopen(self):
        self.a.add('p','reference','video','s'); self.a.close(); self.a=Archive(self.path); self.assertEqual(len(self.a.search('p','video',include_pending=True)),1)
    def test_expiry(self):
        self.a.add('p','experience','video','s',ttl=.001); time.sleep(.02); self.assertEqual(self.a.search('p','video',include_pending=True),[])
    def test_delete(self):
        i=self.a.add('p','user','video','s'); self.assertTrue(self.a.delete('p',i)); self.assertEqual(self.a.search('p','video',include_pending=True),[])
    def test_permissions(self):
        i=self.a.add('p','performance','video','s'); self.assertRaises(PermissionError,self.a.review,'p',i,approved=True,reviewer='agent')
if __name__=='__main__': unittest.main()
