import unittest
from datetime import date,timedelta
from tom_capital import backtest,load_prices
from tempfile import TemporaryDirectory
from pathlib import Path

class CapitalTests(unittest.TestCase):
    def rows(self, prices):
        return [(date(2025,1,1)+timedelta(days=i),p) for i,p in enumerate(prices)]
    def test_no_lookahead(self):
        r=backtest(self.rows([10,11,12,13]),window=2)
        self.assertEqual(r['trades'][0],('2025-01-03','BUY',12))
    def test_fee(self):
        rows=self.rows([10,11,12,13]); self.assertLess(backtest(rows,window=2)['final_equity'],backtest(rows,window=2,fee_bps=0)['final_equity'])
    def test_risk(self):
        r=backtest(self.rows([10,11,12,5,20,30]),window=2)
        self.assertTrue(r['risk_stopped']); self.assertEqual(len(r['trades']),2)
    def test_invalid(self):
        with self.assertRaises(ValueError): backtest(self.rows([10,float('nan'),12]),window=2)
    def test_csv(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'p.csv'; p.write_text('date,close\n2025-01-01,10\n2025-01-02,11\n2025-01-03,12\n'); self.assertEqual(len(load_prices(p)),3)
