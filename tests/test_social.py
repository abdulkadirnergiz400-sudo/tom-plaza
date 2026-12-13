import unittest,tempfile,shutil,subprocess
from pathlib import Path
from tom_social import Social,FIELDS
@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg gerekli')
class SocialTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); p=Path(self.tmp.name); self.video=p/'test.mp4'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=black:s=64x64:d=1','-c:v','mpeg4',str(self.video)],check=True)
        self.s=Social(p/'db',p/'archive')
    def add(self,rights='owned'):
        return self.s.ingest('media','youtube','https://youtu.be/example',self.video,rights,'test fixture')
    def notes(self,i): self.s.analyze('media',i,dict.fromkeys(FIELDS,'test'),[{'start':0,'end':0.5,'description':'test'}])
    def test_brief(self):
        i=self.add(); self.notes(i); self.assertFalse(self.s.brief('media',i)['publish_allowed'])
    def test_rights(self):
        i=self.add('unknown'); self.notes(i)
        with self.assertRaises(PermissionError): self.s.brief('media',i)
    def test_no_analysis(self):
        with self.assertRaises(PermissionError): self.s.brief('media',self.add())
    def test_project(self):
        with self.assertRaises(KeyError): self.s.get('other',self.add())
    def test_source(self):
        with self.assertRaises(ValueError): self.s.ingest('media','youtube','https://evil.example',self.video)
    def test_tamper(self):
        i=self.add(); self.notes(i); (self.s.archive/self.s.get('media',i)['file']).write_bytes(b'changed')
        with self.assertRaises(ValueError): self.s.brief('media',i)
