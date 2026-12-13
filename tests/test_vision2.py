import unittest,tempfile
from pathlib import Path
from unittest.mock import patch,Mock
from tom_vision2 import analyze,director_draft
class Vision2Test(unittest.TestCase):
    def test_observations(self):
        with tempfile.TemporaryDirectory() as d:
            with patch('tom_vision2.inspect',return_value=(Path(d),{'samples':[{'second':0,'file':'x.jpg'}],'duration':2})):
                _,r=analyze(None,'p','id',d,vision=lambda p:'İki kişi')
                self.assertEqual(r['vision_status'],'unverified'); self.assertFalse(r['publish_allowed'])
    def test_missing_model(self):
        with tempfile.TemporaryDirectory() as d:
            with patch('tom_vision2.inspect',return_value=(Path(d),{'samples':[],'duration':2})):
                _,r=analyze(None,'p','id',d); self.assertEqual(r['vision_status'],'not_analyzed')
    def test_rights_gate(self):
        s=Mock(); s.brief.side_effect=PermissionError
        with self.assertRaises(PermissionError): director_draft(s,'p','id',{})
    def test_wrong_reference(self):
        with self.assertRaises(ValueError): director_draft(Mock(),'p','id',{'reference':'other'})
