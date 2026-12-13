import unittest, tempfile, zipfile, json, csv, io
from tom_digital import create_planner, economics
class DigitalTests(unittest.TestCase):
    def test_product(self):
        with tempfile.TemporaryDirectory() as d:
            p=create_planner(d,'Habit tracker',['Water','Read'],['planner'],7)
            with zipfile.ZipFile(p/'customer_product.zip') as z:
                rows=list(csv.reader(io.StringIO(z.read('habit_tracker.csv').decode('utf-8-sig'))))
                self.assertEqual(len(rows),8); self.assertEqual(rows[0],['Day','Water','Read'])
                self.assertEqual(len(z.namelist()),2)
            self.assertEqual(json.loads((p/'listing_draft.json').read_text())['status'],'draft')
    def test_economics(self):
        self.assertEqual(economics(10,.1,1,2)['net'],'6.00')
    def test_invalid_money(self):
        for v in ['NaN',-1,2]:
            with self.assertRaises(ValueError): economics(10,v,0,0)
    def test_formula(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError): create_planner(d,'test',[' =1'],['tag'])
    def test_duplicates(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError): create_planner(d,'test',['Read','read'],['tag'])
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertNotEqual(create_planner(d,'test',['Read'],['tag']),create_planner(d,'test',['Read'],['tag']))
