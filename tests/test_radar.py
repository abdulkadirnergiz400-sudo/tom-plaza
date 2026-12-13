import unittest,tempfile,os
from tom_radar import Radar
class RadarTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.now=1000000; self.stars=10; self.calls=[]; self.rev='a'; self.r=Radar(os.path.join(self.tmp.name,'r.db'),self.fetch,lambda:self.now)
 def tearDown(self): self.tmp.cleanup()
 def fetch(self,url):
  self.calls.append(url); return {'items':[{'full_name':'org/repo','stargazers_count':self.stars,'pushed_at':self.rev}]}
 def scan(self,d='capital'): return self.r.scan(d,True)['candidates'][0]
 def test_approval(self):
  with self.assertRaises(PermissionError): self.r.scan('capital')
  self.assertFalse(self.calls)
 def test_budget(self): self.scan(); self.assertEqual(len(self.calls),10)
 def test_missing(self): self.assertIsNone(self.scan()['changes']['1'])
 def test_history(self):
  self.scan(); self.now+=86400; self.stars=20; self.assertEqual(self.scan()['changes']['1']['delta'],10)
 def test_three_seven(self):
  self.scan(); self.now+=3*86400; self.stars=30; self.assertEqual(self.scan()['changes']['3']['delta'],20); self.now+=4*86400; self.stars=50; self.assertEqual(self.scan()['changes']['7']['delta'],40)
 def test_scope(self):
  self.scan(); self.now+=86400; self.assertIsNone(self.scan('bobo')['changes']['1'])
 def test_revision(self):
  self.scan(); self.now+=1; self.rev='b'; self.assertTrue(self.scan()['revision_changed'])
 def test_unknown(self): self.assertEqual(self.scan()['origin'],'unknown')
 def test_report(self): self.assertIn('veri yok',self.r.report(self.r.scan('media',True)))
 def test_failure(self):
  self.r.fetch=lambda _: (_ for _ in ()).throw(OSError()); self.assertEqual(self.r.scan('capital',True)['status'],'needs_review')
