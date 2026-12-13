"""Interactive live entry point; never runs benchmark automatically."""
import getpass, json, tempfile
from pathlib import Path
from mas.config import load_config
from mas.orchestration.orchestrator import Orchestrator
from mas.llm.free_gateway import MODELS, GatewaySession

def main():
    print('TOM 2.0 — Canlı model bağlantısı')
    print('FreeLLMAPI üzerinde seçili modellerin ücretsiz olduğunu kontrol edin. TOM sağlayıcı faturasını bağımsız doğrulayamaz.')
    key=getpass.getpass('FreeLLMAPI anahtarı (gizli): ').strip()
    if not key: return
    cfg=load_config('config.yaml'); cfg['system'].update(max_calls=3,judge=MODELS[0]); cfg['resilience']['max_attempts']=1
    cfg['models']=[dict(id=m,backend='free_gateway',capabilities=['genel','kod','analiz','özet','yaratıcı','sınıflandırma'],cost_in=0,cost_out=0,benchmark=False) for m in MODELS]
    cfg['memory']['episodic_db']='data/live_episodes.db'
    Path('data').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'live.json'; p.write_text(json.dumps(cfg),encoding='utf-8'); orch=Orchestrator(str(p))
        while True:
            task=input('\nTOM’a hedef ver (çıkış için boş bırak): ').strip()
            if not task: break
            if input('En fazla 3 canlı çağrı; ücretsiz rotaları kontrol ettin mi? EVET: ')!='EVET': continue
            session=GatewaySession(key,True)
            try:
                for m in orch.models:
                    m.backend.blocked=False; m.backend.session=session
                result=orch.handle(task); print(result.final_text); print('Modeller:', ', '.join(result.decision.used_models))
            except Exception as e: print('Görev tamamlanamadı:',type(e).__name__)
            finally:
                session.approved=False; session.key=''
                for m in orch.models: m.backend.session=None
if __name__=='__main__': main()
