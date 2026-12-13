import unittest,tempfile
from pathlib import Path
from tom_forge import Forge
from tom_asia import radar_queries,radar_batch
class TestForge(unittest.TestCase):
    def test_review(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); r=p/'repo'; r.mkdir(); (r/'SKILL.md').write_text('hello'); (r/'x.py').write_text('import subprocess'); f=Forge(p/'db'); a=f.review(r); self.assertEqual(a['flags'],['x.py']); self.assertEqual(a['status'],'needs_review'); self.assertEqual(a['skills'],['SKILL.md']); (r/'x.py').write_text('pass'); self.assertNotEqual(a['digest'],f.review(r)['digest'])
    def test_limit(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); r=p/'repo'; r.mkdir(); (r/'big').write_bytes(b'x'*1000001)
            with self.assertRaises(ValueError): Forge(p/'db').review(r)
    def test_radar(self):
        q=radar_queries('video'); self.assertEqual([x[0] for x in q].count('china'),5); self.assertEqual(len(q),10)
        with self.assertRaises(PermissionError): radar_batch(None,'video')
if __name__=='__main__': unittest.main()
