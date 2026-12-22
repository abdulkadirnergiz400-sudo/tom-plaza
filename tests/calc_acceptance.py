"""Optional real spreadsheet calculation test. Run from the repository root."""
from datetime import datetime
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from openpyxl import load_workbook

from mas.tasks import product_engine as engine, product_registry as registry
from unit.test_multi_products import definition


class CalcAcceptance(unittest.TestCase):
    def test_all_products(self):
        executable = shutil.which("soffice") or r"C:\Program Files\LibreOffice\program\soffice.com"
        self.assertTrue(Path(executable).is_file(), "Install LibreOffice Calc for this optional check")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            output = root / "results"
            output.mkdir()
            cases = {}
            for p in registry.REGISTRY.values():
                for theme in p.themes:
                    book = load_workbook(BytesIO(engine.render("xlsx", definition(p, theme))))
                    sheet = book.worksheets[1]
                    if p == registry.BUDGET:
                        sheet["D6"] = 5000
                        book.worksheets[2]["D6"] = 5200
                        expected = {"D7": -200, "D8": "BÜTÇE AÇIĞI"}
                    elif p == registry.SAVINGS:
                        for i, row in enumerate(((5000, 1250, 800), (2000, 2500, 100), (1000, 100, 0)), 6):
                            for j, value in enumerate(row, 2):
                                sheet.cell(i, j).value = value
                        expected = {"E6": 3750, "F6": 5, "G6": .25, "F7": 0, "F8": "—"}
                    elif p == registry.EXAM:
                        sheet["B6"], sheet["B7"], sheet["D6"] = "A", "B", "Tamamlandı"
                        sheet["C6"], sheet["E6"] = datetime(2024, 2, 28), 1
                        sheet["C7"] = datetime(2026, 12, 29)
                        expected = {"F6": datetime(2024, 2, 29), "F7": datetime(2027, 1, 5), "E31": .5}
                    else:
                        sheet["B4"] = datetime(2024, 2, 1)
                        for row in (6, 7, 34, 35, 36):
                            sheet[f"C{row}"] = "Evet"
                        expected = {"B34": datetime(2024, 2, 29), "B35": None, "C38": 2/7, "C42": 1, "C43": 3/29}
                    path = root / f"{p.key}-{theme}.xlsx"
                    book.save(path)
                    cases[path] = expected
            subprocess.run([executable, "-env:UserInstallation="+(root/"profile").as_uri(), "--headless",
                            "--convert-to", "xlsx", "--outdir", str(output), *map(str, cases)],
                           check=True, timeout=180)
            for path, expected in cases.items():
                sheet = load_workbook(output / path.name, data_only=True).worksheets[-1]
                for cell, value in expected.items():
                    with self.subTest(file=path.name, cell=cell):
                        actual = sheet[cell].value
                        if isinstance(value, float):
                            self.assertAlmostEqual(actual, value)
                        else:
                            self.assertEqual(actual, value)


if __name__ == "__main__":
    unittest.main()
