import unittest,tempfile,zipfile
from pathlib import Path
from tom_academy import Academy
class AcademyTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.root=Path(self.tmp.name); self.a=Academy(self.root/'a.db'); self.p=self.root/'book.txt'; self.p.write_text('Pazarlama stratejisi',encoding='utf-8')
    def add(self): return self.a.ingest(self.p,'p','commerce',approved=True)
    def test_approval(self):
        with self.assertRaises(PermissionError): self.a.ingest(self.p,'p','commerce')
    def test_search_dedup(self):
        self.assertEqual(self.add(),self.add()); self.assertEqual(len(self.a.search('p','commerce','Pazarlama')),1)
    def test_scope(self):
        self.add(); self.assertFalse(self.a.search('p','media','Pazarlama')); self.assertFalse(self.a.search('q','commerce','Pazarlama'))
    def test_delete(self):
        self.a.delete('p','commerce',self.add()); self.assertFalse(self.a.search('p','commerce','Pazarlama'))
    def test_epub(self):
        p=self.root/'book.epub'
        with zipfile.ZipFile(p,'w') as z: z.writestr('chapter.xhtml','<p>Bilim</p><script>secret</script>')
        self.a.ingest(p,'p','ogrenici_ede',approved=True); self.assertTrue(self.a.search('p','ogrenici_ede','Bilim')); self.assertFalse(self.a.search('p','ogrenici_ede','secret'))
    def test_pdf(self):
        from reportlab.pdfgen import canvas
        p=self.root/'book.pdf'; c=canvas.Canvas(str(p)); c.drawString(50,700,'Science'); c.save(); self.a.ingest(p,'p','media',approved=True); self.assertEqual(self.a.search('p','media','Science')[0]['location'],'page 1:0')
