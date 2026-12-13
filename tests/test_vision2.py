import unittest,tempfile
from pathlib import Path
from unittest.mock import patch,Mock
from tom_vision2 import analyze,director_draft,LocalVision
from types import SimpleNamespace
import hashlib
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
    def test_local_model_security_options(self):
        processor=Mock()
        model=Mock()
        fake=SimpleNamespace(AutoProcessor=processor,Qwen2VLForConditionalGeneration=model)
        with tempfile.TemporaryDirectory() as d, patch.dict('sys.modules',{'transformers':fake}):
            LocalVision(d)
            processor.from_pretrained.assert_called_once_with(str(Path(d).resolve()),local_files_only=True,trust_remote_code=False)
            model.from_pretrained.assert_called_once_with(str(Path(d).resolve()),local_files_only=True,trust_remote_code=False,use_safetensors=True)
    def test_audio_rejects_archive_escape(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            archive=root/'archive'; archive.mkdir()
            outside=root/'outside.mp4'; outside.write_bytes(b'video')
            ident=hashlib.sha256(outside.read_bytes()).hexdigest()
            social=Mock(archive=archive)
            social.get.return_value={'file':'../outside.mp4'}
            with patch('tom_vision2.inspect',return_value=(root,{'samples':[],'duration':2})), patch('tom_vision2.subprocess.run') as run:
                _,report=analyze(social,'p',ident,root,speech=Mock())
                run.assert_not_called()
                self.assertEqual(report['speech_status'],'failed')
