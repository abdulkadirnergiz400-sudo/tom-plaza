import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from tom_director import Director
class DirectorTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.d=Director(Path(self.tmp.name)/'d.db')
        for name in ('A','B'): self.d.character('p',name,25,'saç','neşeli','gömlek',True)
    def test_version(self):
        self.assertEqual(self.d.character('p','A',25,'yeni','neşeli','gömlek',True),2)
        self.assertEqual(self.d.get('p','A',1)['appearance'],'saç')
    def test_minor(self):
        with self.assertRaises(ValueError): self.d.character('p','C',17,'a','b','c',True)
    def test_approval(self):
        with self.assertRaises(ValueError): self.d.character('p','C',25,'a','b','c')
    def test_scope(self):
        with self.assertRaises(KeyError): self.d.get('other','A',1)
    @patch('tom_director.director_draft',return_value={'reference':'r'})
    def test_plan(self,m):
        s=dict(duration=8,action='gülümse',camera='yakın',dialogue='merhaba',setting='ev')
        p=self.d.plan(None,'p','r',{},[('A',1),('B',1)],[s,s],'merak')
        self.assertEqual(p['duration'],16); self.assertFalse(p['publish_allowed']); self.assertEqual(p['storyboard'][1]['start'],8)
        self.assertIn('fictional_adult_cast',p['storyboard'][0]['prompt'])
        s['duration']=float('nan')
        with self.assertRaises(ValueError): self.d.plan(None,'p','r',{},[('A',1),('B',1)],[s],'merak')
    @patch('tom_director.director_draft',side_effect=PermissionError)
    def test_reference_gate(self,m):
        with self.assertRaises(PermissionError): self.d.plan(None,'p','r',{},[],[],'hook')
