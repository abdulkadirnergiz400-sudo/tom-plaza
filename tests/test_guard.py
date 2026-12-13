import unittest, sys, tempfile, os, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from mas.agents.agent import OutputValidator
from mas.routing.router import CapabilityClassifier
from mas.orchestration.orchestrator import Orchestrator
from mas.resilience.errors import OutputError, CircuitBreaker
class Guard(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.old=os.getcwd(); os.chdir(self.tmp.name)
        self.o=Orchestrator(str(Path(__file__).resolve().parents[1]/'config.yaml'))
    def tearDown(self):
        self.o.memory.close()
        os.chdir(self.old); self.tmp.cleanup()
    def test_math(self):
        p=CapabilityClassifier().classify('17 × 23 kaçtır? Sadece sonucu yaz.')
        self.assertEqual(OutputValidator().validate(p,'391'),'391')
        with self.assertRaises(OutputError): OutputValidator().validate(p,'390')
    def test_short(self):
        self.assertEqual(OutputValidator().validate(CapabilityClassifier().classify('Başkent?'),'Ankara'),'Ankara')
    def test_paid(self):
        m=self.o.model_by_id['cloud-mini']; self.o.remaining_calls=6
        self.assertEqual(self.o._call(m,[], 'genel')[1],0)
        self.assertNotIn(m,self.o.router.candidates(self.o.classifier.classify('Merhaba')))
    def test_capability(self):
        self.assertTrue(all('kod' in m.capabilities for m in self.o.router.candidates(self.o.classifier.classify('Python kod yaz'))))
    def test_budget(self):
        self.o.remaining_calls=0
        self.assertEqual(self.o._call(self.o.model_by_id['local-14b'],[], 'genel')[1],0)
    def test_probe(self):
        b=CircuitBreaker(1,0); b.on_failure(); self.assertTrue(b.is_available); self.assertTrue(b.allow()); self.assertFalse(b.allow())
if __name__=='__main__': unittest.main()
