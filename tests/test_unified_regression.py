import tempfile, unittest, os, io
from unittest.mock import patch
from tom_plaza import Desk
from tom_sentinel import Sentinel
from mas.llm.free_gateway import FreeGateway, GatewaySession, MODELS
from mas.resilience.errors import PermanentError
class UnifiedTests(unittest.TestCase):
    def test_remote_local_shared_queue(self):
        with tempfile.TemporaryDirectory() as p:
            d=Desk(p); s=Sentinel(d.nexus.ops,None,telegram_owner=12345)
            def update(i,who,msg): return {'update_id':i,'message':{'chat':{'type':'private','id':who},'from':{'id':who},'text':msg}}
            task=d.submit('Etsy',['digital'])[0]
            self.assertIsNone(s.handle(update(1,1,f'/onay {task}')))
            s.handle(update(2,12345,f'/onay {task}'))
            self.assertEqual(d.tasks()[0][3],'approved')
            s.handle(update(3,12345,'/gorev digital Yeni ürün'))
            self.assertEqual(d.tasks()[0][2],'Yeni ürün')
    def test_environment_not_authority(self):
        g=FreeGateway({})
        with patch.dict(os.environ,{'TOM_LIVE_APPROVED':'EVET','TOM_API_KEY':'test'}):
            with self.assertRaises(PermanentError): g.complete(MODELS[0],[])
    def test_failure_revokes_shared_session_only(self):
        a,b,c=[FreeGateway({}) for _ in range(3)]
        a.session=b.session=GatewaySession('test',True); c.session=GatewaySession('other',True)
        with patch.object(a.opener,'open',return_value=io.BytesIO(b'{}')):
            with self.assertRaises(PermanentError): a.complete(MODELS[0],[])
        with self.assertRaises(PermanentError): b.complete(MODELS[0],[])
        self.assertTrue(c.session.approved)
