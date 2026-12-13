import unittest
from dataclasses import replace
from tom_reflection import Outcome, compare, summarize
class ReflectionTests(unittest.TestCase):
    def setUp(self): self.base=[Outcome(str(i),'yes','yes',2,2) for i in range(20)]
    def test_gain(self): self.assertEqual(compare(self.base,[replace(r,calls=1) for r in self.base])['status'],'owner_review_required')
    def test_regression(self): self.assertIn('regression',compare(self.base,[replace(self.base[0],answer='no')]+self.base[1:])['reasons'])
    def test_small(self): self.assertIn('insufficient_cases',compare(self.base[:1],self.base[:1])['reasons'])
    def test_labels(self): self.assertRaises(ValueError,compare,self.base,[replace(r,expected='no') for r in self.base])
    def test_mandatory(self): self.assertIn('unsafe_acceptance',compare(self.base,[replace(r,mandatory_pass=False) for r in self.base])['reasons'])
    def test_abstain(self): self.assertEqual(summarize([Outcome('x',None,None,1,1)])['correct_abstentions'],1)
    def test_duplicate(self): self.assertRaises(ValueError,summarize,[self.base[0]]*2)
    def test_no_gain(self): self.assertIn('no_measured_gain',compare(self.base,self.base)['reasons'])
