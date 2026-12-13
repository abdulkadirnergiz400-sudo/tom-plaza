import unittest,tempfile
from pathlib import Path
from tom_commerce import Commerce,economics,source_url
class CommerceTests(unittest.TestCase):
    def test_profit(self):
        r=economics(100,30,10,5,10,.1,2,.1,20)
        self.assertEqual(r['expected_profit'],'27.70')
    def test_break_even(self):
        self.assertEqual(economics(100,30,10,5,10,.1,2,0,20)['break_even_price'],'63.33')
    def test_invalid(self):
        for rate in ('NaN',-1,1):
            with self.assertRaises(ValueError): economics(100,30,10,5,10,rate,2,0,20)
    def test_returns(self):
        self.assertIsNone(economics(100,30,10,5,10,.1,2,1,20)['break_even_price'])
    def test_url(self):
        for u in ('https://alibaba.com.evil.test/x','https://evil.test@alibaba.com/x','http://1688.com/x'):
            with self.assertRaises(ValueError): source_url(u)
    def test_registry(self):
        with tempfile.TemporaryDirectory() as t:
            c=Commerce(Path(t)/'offers.db'); c.record('a','brush','supplier','https://www.alibaba.com/item','USD',2,10)
            self.assertEqual(c.offers('a')[0]['verification'],'unverified'); self.assertEqual(c.offers('b'),[])
