"""Explicitly authorized, loopback-only FreeLLMAPI adapter."""
import json, time, urllib.request, urllib.error
from dataclasses import dataclass, field
from .backends import LLMBackend, LLMResult
from ..resilience.errors import PermanentError, OutputError

MODELS = ('gpt-oss-120b', 'gpt-oss-20b', 'qwen3.8-27b')
BASE = 'http://127.0.0.1:31415/v1'
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

@dataclass
class GatewaySession:
    key: str = field(repr=False)
    approved: bool = False

class FreeGateway(LLMBackend):
    kind = 'free_gateway'
    def __init__(self, options):
        super().__init__(options)
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        self.blocked = False
        self.session = None
    def complete(self, model_id, messages, *, temperature=0.2, max_tokens=512):
        if self.blocked or self.session is None or self.session.approved is not True or model_id not in MODELS:
            raise PermanentError('Canlı çağrı yetkisi yok veya model izinli değil.')
        key = self.session.key
        if not key or '\n' in key or '\r' in key:
            raise PermanentError('API anahtarı eksik veya geçersiz.')
        raw = json.dumps({'model':model_id,'messages':messages,'temperature':temperature,'max_tokens':min(2048,max_tokens),'stream':False},ensure_ascii=False).encode()
        if len(raw)>24000: raise PermanentError('Girdi sınırı aşıldı.')
        req = urllib.request.Request(BASE+'/chat/completions', data=raw, headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
        start=time.monotonic()
        try:
            with self.opener.open(req, timeout=45) as r:
                raw_response=r.read(1024*1024+1)
                if len(raw_response)>1024*1024: raise ValueError('Boyut')
                data=json.loads(raw_response)
            usage=data['usage']; a=usage['prompt_tokens']; b=usage['completion_tokens']
            if type(a) is not int or type(b) is not int or min(a,b)<0: raise ValueError()
            choice=data['choices'][0]; answer=choice['message']['content']
            if choice.get('finish_reason')!='stop' or not isinstance(answer,str) or not answer.strip(): raise ValueError()
        except Exception as exc:
            self.blocked=True
            self.session.approved=False
            status=getattr(exc,'code',None)
            raise PermanentError(f'Canlı çağrı durduruldu; HTTP {status or "belirsiz"}. Yeni onay gerekli.') from None
        return LLMResult(answer,model_id,time.monotonic()-start,a,b,confidence=0.5)
