"""Offline engine v2 regression tests."""
from datetime import date, timedelta
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch

from openpyxl import load_workbook
from pypdf import PdfReader
from mas.tasks import directorate as d, product_engine as engine, product_registry as reg
from mas.tasks import products, product_spec, product_quality, submission
from mas.tasks.models import TaskStatus as S
from unit import test_products
from unit.test_executor import terminal


def definition(p, theme="Modern"):
    return product_spec.architect(dict(choice=p.title, category=p.category, audience=p.audience,
                                       theme=theme, version=p.schema), "a"*64, "b"*32, "c"*64)


class Catalogue(TestCase):
    def test_workbook_rejects_embedded_images_before_loading(self):
        from zipfile import ZipFile
        old = product_spec.architect(dict(category="Bütçe", audience="Öğrenciler",
                                          choice=products.MONTH), "a"*64, "b"*32, "c"*64)
        for spec in (old, definition(reg.SAVINGS)):
            clean = engine.render("xlsx", spec)
            for extra in ("xl/media/image1.jpg", "xl/worksheets/_rels/sheet1.xml.rels"):
                payload = BytesIO(clean)
                with ZipFile(payload, "a") as archive:
                    archive.writestr(extra, b"untrusted")
                with patch("openpyxl.load_workbook") as load, patch("PIL.Image.open") as decode:
                    with self.assertRaisesRegex(ValueError, "workbook parts"):
                        product_quality.inspect("xlsx", payload.getvalue(), spec)
                    load.assert_not_called()
                    decode.assert_not_called()

    def test_product_formats_do_not_decode_images(self):
        with patch("PIL.Image.open", side_effect=AssertionError("unexpected image decoder")) as decode:
            for p in reg.REGISTRY.values():
                for fmt in ("xlsx", "pdf"):
                    self.assertTrue(engine.render(fmt, definition(p)))
            decode.assert_not_called()

    def test_registry(self):
        self.assertEqual(len(reg.REGISTRY), 4)
        self.assertEqual(len(set(p.key for p in reg.REGISTRY.values())), 4)
        with self.assertRaises(TypeError):
            reg.REGISTRY["untrusted"] = reg.HABIT

    def test_unknown_version(self):
        with self.assertRaises(ValueError):
            reg.select(reg.EXAM.title, "Modern", "exam-v999")

    def test_theme_rejected(self):
        with self.assertRaises(ValueError):
            definition(reg.HABIT, "../path")

    def test_wrong_audience(self):
        with self.assertRaises(ValueError):
            products.definition("Test", reg.EXAM.category, "=1+1", reg.EXAM.title, "Modern")

    def test_schema_mutation(self):
        spec = definition(reg.EXAM)
        spec["rules"] = "import os"
        with self.assertRaises(ValueError):
            engine.render("xlsx", spec)

    def test_legacy_identity(self):
        old = product_spec.architect(dict(category="Bütçe", audience="Öğrenciler",
                                          choice=products.MONTH), "a"*64, "b"*32, "c"*64)
        self.assertEqual(old["schema"], "student-budget-v1")
        self.assertEqual(old["design"]["theme"], "Kıyı 1")
        self.assertNotIn("key", old)
        self.assertNotEqual(old["id"], definition(reg.BUDGET)["id"])

    def test_all_themes_preserve_formulas(self):
        for p in reg.REGISTRY.values():
            variants = []
            ids = set()
            for theme in reg.THEMES:
                spec = definition(p, theme)
                ids.add(spec["id"])
                book = load_workbook(BytesIO(engine.render("xlsx", spec)))
                self.assertEqual(book.sheetnames, spec["sheets"])
                variants.append([(s.title, c.coordinate, c.value) for s in book
                                 for row in s for c in row if c.data_type == "f"])
            self.assertEqual(len(ids), 3)
            self.assertTrue(variants[0])
            self.assertEqual(variants[0], variants[1])
            self.assertEqual(variants[1], variants[2])

    def test_pdf_matrix(self):
        for p in reg.REGISTRY.values():
            for theme in reg.THEMES:
                spec = definition(p, theme)
                pdf = PdfReader(BytesIO(engine.render("pdf", spec)))
                self.assertEqual(len(pdf.pages), len(spec["pages"]))
                for label, page in zip(spec["pages"], pdf.pages):
                    self.assertIn(label, page.extract_text())
                    self.assertIn(spec["id"][:12], page.extract_text())

    def test_tampered_formula(self):
        spec = definition(reg.SAVINGS)
        book = load_workbook(BytesIO(engine.render("xlsx", spec)))
        book.worksheets[1]["F6"] = "=E6/D7"
        out = BytesIO()
        book.save(out)
        with self.assertRaises(ValueError):
            product_quality.inspect("xlsx", out.getvalue(), spec)

    def test_pdf_wrong_source(self):
        with self.assertRaises(ValueError):
            product_quality.inspect("pdf", engine.render("pdf", definition(reg.HABIT)),
                                    definition(reg.HABIT, "Minimal"))

    def test_target_boundaries(self):
        sheet = load_workbook(BytesIO(engine.render("xlsx", definition(reg.SAVINGS)))).worksheets[1]
        for r in range(6, 26):
            self.assertEqual(sheet[f"E{r}"].value, f'=IF(B{r}>0,MAX(0,B{r}-C{r}),"")')
            self.assertEqual(sheet[f"F{r}"].value,
                             f'=IF(B{r}>0,IF(E{r}=0,0,IF(D{r}>0,ROUNDUP(E{r}/D{r},0),"—")),"")')
            self.assertEqual(sheet[f"G{r}"].value, f'=IF(B{r}>0,MIN(1,MAX(0,C{r}/B{r})),"")')

    def test_exam_calendar(self):
        sheet = load_workbook(BytesIO(engine.render("xlsx", definition(reg.EXAM)))).worksheets[1]
        self.assertEqual(sheet["F29"].value, '=IF(ISNUMBER(C29),C29+IF(E29="",7,E29),"")')
        self.assertEqual(date(2026,12,29)+timedelta(days=int(sheet["F29"].value.split(",")[2])),
                         date(2027,1,5))
        self.assertEqual(sheet["E31"].value, '=IFERROR(COUNTIFS(B6:B29,"<>",D6:D29,"Tamamlandı")/COUNTA(B6:B29),0)')

    def test_habit_denominator(self):
        sheet = load_workbook(BytesIO(engine.render("xlsx", definition(reg.HABIT)))).worksheets[1]
        self.assertIn("DAY(DATE(YEAR($B$4),MONTH($B$4)+1,0))", sheet["B36"].value)
        self.assertEqual(sheet["C42"].value, '=IFERROR(COUNTIFS(B34:B36,">0",C34:C36,"Evet")/COUNT(B34:B36),"")')
        self.assertEqual(sheet["C43"].value, '=IFERROR(COUNTIFS(B6:B36,">0",C6:C36,"Evet")/COUNT(B6:B36),"")')


class Plans(TestCase):
    setUp = test_products.Products.setUp
    sql = test_products.Products.sql

    def make(self, p=reg.EXAM, theme="Modern"):
        fields = (p.key + " " + theme, products.TEAM, p.category, p.audience, p.title, theme)
        plan = d.save(fields, d.propose(fields)[0])
        d.launch(plan, None)
        return plan

    def test_operator_and_theme_isolation(self):
        plan = self.make()
        other = self.make(theme="Minimal")
        engine.produce(plan.ident)
        self.assertFalse(d.status(other).exports)
        self.assertEqual(d.status(plan).exports, ("xlsx", "pdf"))
        with patch.object(submission, "principal", return_value="other"), self.assertRaises(ValueError):
            engine.produce(plan.ident)

    def test_history(self):
        plan = self.make(reg.HABIT)
        engine.produce(plan.ident)
        engine.produce(plan.ident)
        line, = d.dashboard(products.TEAM)[0]
        self.assertIn("habit-v1 · Modern", line.detail())
        self.assertEqual(line.detail().count("SHA-256"), 2)
        self.assertFalse((self.root / "exports").exists())
        self.assertEqual(self.sql("SELECT count(*) FROM tasks")[0], (4,))

    def test_recovery(self):
        plan = self.make(reg.SAVINGS)
        with patch.object(engine, "render", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            engine.produce(plan.ident)
        engine.produce(plan.ident)
        self.assertEqual(d.status(plan).exports, ("xlsx", "pdf"))

    def test_separate_approval(self):
        plan = self.make()
        engine.produce(plan.ident)
        with terminal("REJECT"):
            self.assertEqual(engine.export(plan.ident, "xlsx"), S.CANCELLED)
        with terminal():
            self.assertEqual(engine.export(plan.ident, "pdf"), S.SUCCEEDED)
            with self.assertRaises(PermissionError):
                engine.export(plan.ident, "pdf")
        self.assertEqual(len(list((self.root/"exports").glob("*/sinav.pdf"))), 1)
        self.assertFalse(list((self.root/"exports").glob("*/*.xlsx")))

    def test_unsafe_filename(self):
        plan = self.make()
        with submission.reader(self.root) as db:
            source = engine.source(db, self.root, plan.ident)
        source.definition["key"] = "../escape"
        with self.assertRaises(ValueError):
            engine.path(self.root, source, "xlsx")
