import tempfile, unittest
from tom_plaza import Desk
class DeskTest(unittest.TestCase):
    def test_flow(self):
        with tempfile.TemporaryDirectory() as p:
            d=Desk(p); self.assertIn('digital',d.suggest('Etsy ürün')['departments']); ids=d.submit('Etsy ürün',['digital']); self.assertEqual(d.tasks()[0][3],'pending'); self.assertTrue(d.decide(ids[0],True)); self.assertEqual(d.tasks()[0][3],'approved'); self.assertFalse(d.decide(ids[0],False)); self.assertEqual(Desk(p).tasks()[0][3],'approved')
    def test_books(self):
        from pathlib import Path
        with tempfile.TemporaryDirectory() as p:
            d=Desk(p); f=Path(p)/'test.txt'; f.write_text('bilim ve kültür',encoding='utf8'); d.academy.ingest(f,'default','management',approved=True); self.assertEqual(d.books()[0][1],'test.txt'); self.assertTrue(d.academy.search('default','management','bilim'))
