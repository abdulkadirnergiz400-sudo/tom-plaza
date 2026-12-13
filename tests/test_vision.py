import unittest,tempfile,subprocess,shutil
from pathlib import Path
from tom_social import Social
from tom_vision import inspect
@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg gerekli')
class VisionTest(unittest.TestCase):
    def test_real_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); video=p/'test.mp4'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=black:s=128x128:d=2','-f','lavfi','-i','color=white:s=128x128:d=2','-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0','-y',str(video)],check=True)
            s=Social(p/'db',p/'archive'); ident=s.ingest('media','youtube','https://youtube.com/test',video)
            folder,r=inspect(s,'media',ident,p/'output')
            self.assertTrue(r['samples']); self.assertTrue(r['cut_candidates']); self.assertFalse(r['publish_allowed']); self.assertEqual(r['semantic_status'],'not_analyzed')
            self.assertTrue((folder/'analysis.json').exists())
            with self.assertRaises(KeyError): inspect(s,'other',ident,p/'output')
            (s.archive/s.get('media',ident)['file']).write_bytes(b'changed')
            with self.assertRaises(ValueError): inspect(s,'media',ident,p/'output')
