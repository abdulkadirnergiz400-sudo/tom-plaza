import unittest, os, io, json
from unittest.mock import patch
from mas.llm.free_gateway import FreeGateway, MODELS, GatewaySession
from mas.resilience.errors import PermanentError
class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.g=FreeGateway({}); self.g.session=GatewaySession("test",True); self.msg=[{'role':'user','content':'Merhaba'}]
    def test_no_approval(self):
        self.g.session.approved=False; self.assertRaises(PermanentError,self.g.complete,MODELS[0],self.msg)
    def test_model(self): self.assertRaises(PermanentError,self.g.complete,'paid',self.msg)
    def test_success(self):
        data={'usage':{'prompt_tokens':5,'completion_tokens':2},'choices':[{'finish_reason':'stop','message':{'content':'Merhaba'}}]}
        with patch.object(self.g.opener,'open',return_value=io.BytesIO(json.dumps(data).encode())) as op:
            self.assertEqual(self.g.complete(MODELS[0],self.msg).text,'Merhaba'); self.assertEqual(op.call_args.args[0].full_url,'http://127.0.0.1:31415/v1/chat/completions')
    def test_unknown_usage_stops(self):
        with patch.object(self.g.opener,'open',return_value=io.BytesIO(b'{}')):
            self.assertRaises(PermanentError,self.g.complete,MODELS[0],self.msg)
        self.assertFalse(self.g.session.approved)
if __name__=='__main__': unittest.main()
