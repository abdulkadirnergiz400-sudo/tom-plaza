import unittest,tempfile
from pathlib import Path
from tom_research import Research,TaskSpec
class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.calls=[]
        def fake(url):
            self.calls.append(url)
            return {'items':[{'html_url':'https://github.com/example/repo','description':'test evidence'}]}
        self.r=Research(Path(self.tmp.name)/'test.db',fake)
    def tearDown(self): self.tmp.cleanup()
    def test_approval(self):
        with self.assertRaises(PermissionError): self.r.run(TaskSpec('test'))
        self.assertEqual(self.calls,[])
    def test_allowlist(self):
        with self.assertRaises(ValueError): self.r.run(TaskSpec('test',network_approved=True),('shell',))
    def test_budget(self):
        with self.assertRaises(ValueError): self.r.run(TaskSpec('test',network_approved=True,max_tools=1))
    def test_evidence(self):
        result=self.r.run(TaskSpec('test',network_approved=True),('github',)); e=result['evidence'][0]
        self.assertEqual(result['status'],'collected'); self.assertEqual(self.r.check_quote('default',e['id'],'test evidence').status,'unknown')
        self.assertEqual(self.r.check_quote('other',e['id'],'test evidence').status,'fail')
    def test_partial(self):
        self.assertEqual(self.r.run(TaskSpec('test',network_approved=True))['status'],'partial')
if __name__=='__main__': unittest.main()
