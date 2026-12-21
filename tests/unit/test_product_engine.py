"""Real formats and graph. All approval fixtures are confined to temporary roots."""
from io import BytesIO
import re
import unittest
from unittest.mock import patch

from openpyxl import load_workbook
from pypdf import PdfReader

from mas.tasks import directorate as d, products, product_engine as e, product_quality as quality
from mas.tasks import product_spec as spec, submission as sub
from mas.tasks.models import TaskStatus as S
from unit.test_executor import terminal
from unit import test_products


def calculate(book):
    """Evaluate only the closed formula grammar used by the workbook, never eval."""
    def value(sheet, ref):
        expr = sheet[ref].value
        if not isinstance(expr, str):
            return expr or 0
        if not expr.startswith("="):
            return expr
        expr = expr[1:].replace("$", "")
        match = re.fullmatch(r"(Gelirler|Giderler)!(D\d+)", expr)
        if match:
            return value(book[match[1]], match[2])
        match = re.fullmatch(r"SUM\((D\d+:D\d+)\)", expr)
        if match:
            return sum(value(sheet, c.coordinate) for row in sheet[match[1]] for c in row)
        match = re.fullmatch(r"SUMIF\(Giderler!(B\d+:B\d+),(A\d+),Giderler!(D\d+:D\d+)\)", expr)
        if match:
            expense = book["Giderler"]
            return sum(b.value or 0 for (a,), (b,) in zip(expense[match[1]], expense[match[3]])
                       if a.value == value(sheet, match[2]))
        match = re.fullmatch(r"(D\d+)-(D\d+)", expr)
        if match:
            return value(sheet, match[1]) - value(sheet, match[2])
        match = re.fullmatch(r'IF\((D\d+)<0,"([^"]+)","([^"]+)"\)', expr)
        if match:
            return match[2] if value(sheet, match[1]) < 0 else match[3]
        raise ValueError(expr)
    return tuple(value(book["Aylık Özet"], f"D{n}") for n in (5, 6, 7, 8, 11, 19))


class Formats(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.params = dict(category="Öğrenci bütçesi", audience="Üniversite öğrencileri", choice=products.MONTH)
        cls.definition = spec.architect(cls.params, "a"*64, "b"*32, "c"*64)
        cls.excel = e.render("xlsx", cls.definition)
        cls.pdf = e.render("pdf", cls.definition)

    def test_definition(self):
        self.assertEqual(self.definition["schema"], "student-budget-v1")
        self.assertEqual(self.definition["source"]["sha256"], "c"*64)
        self.assertNotEqual(self.definition["id"], spec.architect(self.params, "d"*64, "b"*32, "c"*64)["id"])

    def test_unsupported(self):
        for key, val in (("category", "Fotoğraf"), ("choice", products.CHOICES[1]), ("audience", "Firmalar")):
            with self.assertRaises(ValueError):
                spec.architect(dict(self.params, **{key: val}), "a"*64, "b"*32, "c"*64)

    def test_workbook(self):
        book = load_workbook(BytesIO(self.excel))
        self.assertEqual(book.sheetnames, ["Kullanım Rehberi", "Gelirler", "Giderler", "Aylık Özet"])
        self.assertFalse(book["Gelirler"]["D6"].protection.locked)
        self.assertTrue(book["Gelirler"]["D37"].protection.locked)
        self.assertEqual(len(book["Giderler"].data_validations.dataValidation), 3)
        self.assertTrue(all(s.print_area for s in book))
        self.assertIsNone(book.vba_archive)

    def test_independent_calculation(self):
        book = load_workbook(BytesIO(self.excel))
        inc, out = book["Gelirler"], book["Giderler"]
        self.assertEqual(calculate(book), (0, 0, 0, "DENGEDE", 0, 0))
        inc["D6"], inc["D35"] = 1300, 200.25
        out["B6"], out["D6"] = "Barınma", 1100
        out["B12"], out["D12"] = "Diğer", 50.25
        out["B35"], out["D35"] = "Barınma", 100
        self.assertEqual(calculate(book), (1500.25, 1250.25, 250, "DENGEDE", 1200, 50.25))
        out["D35"] = 350
        self.assertEqual(calculate(book)[2:4], (0, "DENGEDE"))
        out["D35"] = 351
        self.assertEqual(calculate(book)[2:4], (-1, "BÜTÇE AÇIĞI"))

    def test_broken_reference(self):
        book = load_workbook(BytesIO(self.excel))
        book["Gelirler"]["D37"] = "=SUM(D6:D34)"
        bad = BytesIO()
        book.save(bad)
        with self.assertRaises(ValueError):
            quality.inspect("xlsx", bad.getvalue(), self.definition)

    def test_pdf_content(self):
        pages = PdfReader(BytesIO(self.pdf)).pages
        self.assertEqual(len(pages), 5)
        for page, text in zip(pages, ("Üniversite öğrencileri", "Kayıt tut", "İletişim",
                                      "Gün", "Gelecek ay neyi değiştireceğim?")):
            self.assertIn(text, page.extract_text())

    def test_foreign_definition(self):
        for fmt, data in (("xlsx", self.excel), ("pdf", self.pdf)):
            with self.assertRaises(ValueError):
                quality.inspect(fmt, data, dict(self.definition, id="d"*64))

    def test_corrupt_files(self):
        for fmt in e.FORMATS:
            with self.assertRaises(Exception):
                quality.inspect(fmt, b"not a document", self.definition)


class Production(unittest.TestCase):
    sql = test_products.Products.sql
    save = test_products.Products.save

    def setUp(self):
        test_products.Products.setUp(self)
        self.fields = (*self.fields[:-1], products.MONTH)
        self.plan = self.save()
        d.launch(self.plan, None)
        with sub.reader(self.root) as db:
            self.src = e.source(db, self.root, self.plan.ident)

    def make(self):
        e.produce(self.plan.ident)
        return e.path(self.root, self.src, "xlsx")

    def test_persistence_and_isolation(self):
        target = self.make()
        self.assertFalse(target.exists())
        second = self.save("İkinci plan")
        d.launch(second, None)
        self.assertFalse(d.status(second).exports)
        self.assertEqual(d.status(self.plan).exports, e.FORMATS)
        self.assertIn("SHA-256", d.dashboard(products.TEAM)[0][-1].detail())
        self.assertFalse(self.sql("SELECT * FROM operator_decisions"))
        self.assertEqual(len(self.sql("SELECT * FROM artifacts WHERE kind LIKE 'product_%'")), 2)

    def test_wrong_operator(self):
        target = self.make()
        with patch.object(sub, "principal", return_value="other"), terminal(), self.assertRaises(ValueError):
            e.export(self.plan.ident, "xlsx")
        self.assertFalse(target.exists())

    def test_changed_brief(self):
        self.sql("UPDATE artifacts SET status='draft' WHERE kind='summary_draft'")
        with self.assertRaises(ValueError):
            self.make()
        self.assertEqual(len(self.sql("SELECT * FROM tasks")), 2)

    def test_wrong_product(self):
        self.fields = (*self.fields[:-1], products.CHOICES[1])
        plan = self.save("Eski")
        d.launch(plan, None)
        with self.assertRaises(ValueError):
            e.produce(plan.ident)
        self.assertFalse(d.status(plan).can_generate)

    def test_tamper(self):
        target = self.make()
        digest, = self.sql("SELECT digest FROM artifacts WHERE kind='product_xlsx'")[0]
        (self.root / "artifacts" / digest[:2] / digest).write_bytes(b"changed")
        with terminal(), self.assertRaises(ValueError):
            e.export(self.plan.ident, "xlsx")
        self.assertFalse(target.exists())
        self.assertFalse(d.status(self.plan).exports)

    def test_not_interactive(self):
        with patch("sys.stdin.isatty", return_value=False), self.assertRaises(PermissionError):
            e.export(self.plan.ident, "pdf")

    def test_path(self):
        for fmt in ("../xlsx", "xlsm", "pdf/../", "cmd"):
            with self.assertRaises(ValueError):
                e.path(self.root, self.src, fmt)

    def test_linked_folder(self):
        target = self.make()
        import os
        import stat
        target.parent.parent.mkdir()
        original = type(target).lstat

        def linked(path):
            if path == target.parent:
                return os.stat_result((stat.S_IFLNK, 0, 0, 1, 0, 0, 0, 0, 0, 0))
            return original(path)

        with patch.object(type(target), "lstat", linked), terminal(), self.assertRaises(OSError):
            e.export(self.plan.ident, "xlsx")
        self.assertFalse(target.exists())

    def test_existing_link_refused(self):
        target = self.make()
        target.parent.parent.mkdir()
        outside = self.root.parent / "other"
        outside.mkdir()
        try:
            target.parent.symlink_to(outside, target_is_directory=True)
        except OSError:
            # Windows without symlink privilege: exercise the reparse-point branch.
            from types import SimpleNamespace
            from contextlib import contextmanager

            @contextmanager
            def reparse():
                original = type(target).lstat
                def junction(path):
                    if path == target.parent:
                        return SimpleNamespace(st_mode=0, st_file_attributes=1024)
                    return original(path)
                with patch.object(type(target), "lstat", junction):
                    yield

            with reparse(), terminal(), self.assertRaises(OSError):
                e.export(self.plan.ident, "xlsx")
        else:
            with terminal(), self.assertRaises(OSError):
                e.export(self.plan.ident, "xlsx")
        self.assertFalse(list(outside.iterdir()))

    def test_collision(self):
        target = self.make()
        target.parent.mkdir(parents=True)
        target.write_bytes(b"original")
        with terminal(), self.assertRaises(PermissionError):
            e.export(self.plan.ident, "xlsx")
        self.assertEqual(target.read_bytes(), b"original")

    def test_reject(self):
        target = self.make()
        with terminal("REJECT"):
            self.assertEqual(e.export(self.plan.ident, "xlsx"), S.CANCELLED)
        self.assertFalse(target.exists())
        self.assertEqual(d.status(self.plan).exports, ("pdf",))

    def test_close_and_export(self):
        target = self.make()
        with terminal(), patch("builtins.input", side_effect=EOFError):
            self.assertEqual(e.export(self.plan.ident, "xlsx"), S.AWAITING_APPROVAL)
        self.assertFalse(target.exists())
        with terminal():
            self.assertEqual(e.export(self.plan.ident, "xlsx"), S.SUCCEEDED)
            with self.assertRaises(PermissionError):
                e.export(self.plan.ident, "xlsx")
            self.assertEqual(e.export(self.plan.ident, "pdf"), S.SUCCEEDED)
        self.assertEqual(d.status(self.plan).receipt.count("Dışa aktarıldı"), 2)
        self.assertEqual(len(self.sql("SELECT * FROM operator_decisions")), 2)
        with sub.reader(self.root) as db:
            for fmt in e.FORMATS:
                self.assertEqual(e.path(self.root, self.src, fmt).read_bytes(), e.binary(db, self.root, self.src, fmt)[2])

    def test_partial_export_is_not_repeated(self):
        target = self.make()
        with terminal(), patch.object(e.os, "fsync", side_effect=OSError):
            self.assertEqual(e.export(self.plan.ident, "xlsx"), S.INTERRUPTED)
        self.assertTrue(target.exists())
        with terminal(), self.assertRaises(PermissionError):
            e.export(self.plan.ident, "xlsx")

    def test_interrupted_generation(self):
        with patch.object(e, "render", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.make()
        self.assertFalse(self.make().exists())
        self.assertEqual(d.status(self.plan).exports, e.FORMATS)
