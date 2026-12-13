import unittest,tempfile,hashlib,json,shutil,subprocess
from pathlib import Path
from tom_studio import render_preview
class StudioTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.root=Path(self.tmp.name)
        self.plan={'reference':'r','storyboard':[{'start':0,'end':1}], 'duration':1}
        self.plan['plan_id']=hashlib.sha256(json.dumps(self.plan,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    def test_approval(self):
        with self.assertRaises(PermissionError): render_preview(self.plan,[],self.root/'a.mp4')
    def test_tamper(self):
        self.plan['duration']=2
        with self.assertRaises(ValueError): render_preview(self.plan,[],self.root/'a.mp4',True)
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
    def test_real_preview(self):
        from PIL import Image
        img=self.root/'a.png'; Image.new('RGB',(64,64),'red').save(img)
        out=self.root/'a.mp4'; result=render_preview(self.plan,[img],out,True)
        self.assertFalse(result['publish_allowed']); self.assertGreater(out.stat().st_size,0)
        data=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(out)]))
        self.assertEqual((data['streams'][0]['width'],data['streams'][0]['height']),(540,960))
        with self.assertRaises(ValueError): render_preview(self.plan,[img],out,True)
