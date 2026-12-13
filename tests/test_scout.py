import unittest,tempfile,os
from tom_scout import Scout
class ScoutTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.calls=[]; self.rev='a'; self.s=Scout(os.path.join(self.tmp.name,'s.db'),self.fetch)
 def tearDown(self): self.tmp.cleanup()
 def fetch(self,url):
  self.calls.append(url)
  return {'items':[{'full_name':'org/repo','pushed_at':self.rev,'license':{'spdx_id':'MIT'}}]} if 'github' in url else [{'id':'org/model'}]
 def test_permission(self):
  with self.assertRaises(PermissionError): self.s.discover('ai')
  self.assertEqual(self.calls,[])
 def test_dedup(self):
  self.assertTrue(self.s.discover('ai',approved=True)['candidates'][0]['new'])
  self.assertFalse(self.s.discover('ai',approved=True)['candidates'][0]['new']); self.assertEqual(len(self.s.registry()),2)
 def test_scope(self):
  self.s.discover('ai',project='a',approved=True); self.assertEqual(self.s.registry('b'),[])
 def test_change(self):
  self.s.discover('ai',approved=True); self.rev='b'; self.assertTrue(self.s.discover('ai',approved=True)['candidates'][0]['changed']); self.assertTrue(any(x['status']=='needs_review' for x in self.s.registry()))
 def test_unknown(self):
  self.s.discover('ai',approved=True); self.assertEqual(self.s.registry()[0]['checks']['security'],'unknown')
 def test_invalid_source(self):
  with self.assertRaises(ValueError): self.s.discover('ai',approved=True,sources=('shell',))
if __name__=='__main__': unittest.main()
