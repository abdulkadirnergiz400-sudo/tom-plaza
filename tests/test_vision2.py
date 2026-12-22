import unittest,tempfile
from pathlib import Path
from unittest.mock import patch,Mock
from tom_vision2 import analyze,director_draft,LocalVision,verify_model_directory
from types import SimpleNamespace
import hashlib,json
class Vision2Test(unittest.TestCase):
    @patch('tom_vision2._require_vision_runtime')
    def test_reject_foreign_frame_before_processing(self, _trusted_fixture):
        from PIL import Image, UnidentifiedImageError
        vision = LocalVision.__new__(LocalVision)
        vision.processor = Mock()
        with tempfile.TemporaryDirectory() as d, patch.dict('sys.modules', {'torch': Mock()}):
            frame = Path(d) / 'frame_00.jpg'
            for fmt, mode in [('TIFF', 'I'), ('PNG', 'RGB')]:
                with self.subTest(fmt=fmt):
                    Image.new(mode, (16, 16)).save(frame, format=fmt)
                    with self.assertRaises(UnidentifiedImageError):
                        vision(frame)
            Image.new('RGB', (481, 32)).save(frame)
            with self.assertRaises(ValueError):
                vision(frame)
            vision.processor.assert_not_called()

    @patch('tom_vision2._require_vision_runtime')
    def test_jpeg_preview_reaches_processor(self, _trusted_fixture):
        from PIL import Image
        vision = LocalVision.__new__(LocalVision)
        from unittest.mock import MagicMock
        vision.processor = Mock(return_value=MagicMock())
        vision.processor.batch_decode.return_value = ['ok']
        vision.model = MagicMock()
        with tempfile.TemporaryDirectory() as d, patch.dict('sys.modules', {'torch': MagicMock()}):
            frame = Path(d) / 'frame_00.jpg'
            Image.new('RGB', (480, 320)).save(frame)
            self.assertEqual(vision(frame), 'ok')
            self.assertEqual(vision.processor.call_args.kwargs['images'][0].mode, 'RGB')

    def test_vision_fails_closed_before_model_or_decoder(self):
        # The call guard also protects instances created before a policy change.
        with patch('tom_vision2.verify_model_directory') as verify, patch('PIL.Image.open') as decode:
            for installed in ('12.3.0', '13.0.0', '13.1.0.dev0', 'unknown'):
                with self.subTest(installed=installed), patch('importlib.metadata.version', return_value=installed):
                    with self.assertRaisesRegex(PermissionError, 'LocalVision'):
                        LocalVision('model', manifest_path='manifest', manifest_sha256='0'*64)
                    with self.assertRaisesRegex(PermissionError, 'LocalVision'):
                        LocalVision.__new__(LocalVision)(Path('untrusted.jpg'))
            verify.assert_not_called()
            decode.assert_not_called()

    def test_missing_pillow_cannot_enable_vision(self):
        from importlib.metadata import PackageNotFoundError
        with patch('importlib.metadata.version', side_effect=PackageNotFoundError):
            with self.assertRaises(PermissionError):
                LocalVision.__new__(LocalVision)(Path('untrusted.jpg'))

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
    @patch('tom_vision2._require_vision_runtime')
    def test_local_model_security_options(self, _trusted_fixture):
        processor=Mock()
        model=Mock()
        fake=SimpleNamespace(AutoProcessor=processor,Qwen2VLForConditionalGeneration=model)
        with tempfile.TemporaryDirectory() as d, patch.dict('sys.modules',{'transformers':fake}):
            root,manifest,digest=self.model_fixture(Path(d))
            LocalVision(root,manifest_path=manifest,manifest_sha256=digest)
            processor.from_pretrained.assert_called_once_with(str(root.resolve()),local_files_only=True,trust_remote_code=False)
            model.from_pretrained.assert_called_once_with(str(root.resolve()),local_files_only=True,trust_remote_code=False,use_safetensors=True)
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
    def model_fixture(self,base):
        root=base/'model'; root.mkdir()
        (root/'model.safetensors').write_bytes(b'fake fixture only')
        manifest=base/'manifest.json'
        record={'kind':'vision','source':'test fixture','revision':'a'*40,'license':'Apache-2.0','reviewed_by':'test','files':{'model.safetensors':hashlib.sha256(b'fake fixture only').hexdigest()}}
        manifest.write_text(json.dumps(record),encoding='utf8')
        return root,manifest,hashlib.sha256(manifest.read_bytes()).hexdigest()
    def test_model_manifest_rejects_tampering(self):
        with tempfile.TemporaryDirectory() as d:
            root,manifest,digest=self.model_fixture(Path(d))
            self.assertEqual(verify_model_directory(root,manifest_path=manifest,manifest_sha256=digest,kind='vision'),root.resolve())
            (root/'model.safetensors').write_bytes(b'tampered')
            with self.assertRaises(ValueError): verify_model_directory(root,manifest_path=manifest,manifest_sha256=digest,kind='vision')
    def test_model_manifest_rejects_extra_code(self):
        with tempfile.TemporaryDirectory() as d:
            root,manifest,digest=self.model_fixture(Path(d))
            (root/'custom.py').write_text('pass')
            with self.assertRaises(ValueError): verify_model_directory(root,manifest_path=manifest,manifest_sha256=digest,kind='vision')
    def test_model_manifest_rejects_wrong_digest(self):
        with tempfile.TemporaryDirectory() as d:
            root,manifest,digest=self.model_fixture(Path(d))
            with self.assertRaises(ValueError): verify_model_directory(root,manifest_path=manifest,manifest_sha256='0'*64,kind='vision')
