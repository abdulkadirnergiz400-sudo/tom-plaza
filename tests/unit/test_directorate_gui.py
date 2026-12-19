"""Headless checks for the General Directorate GUI wiring.

No Tk root or display server is required; the source is inspected as syntax
rather than importing a windowed application.
"""
import ast
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]


class DirectorateGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "tom_plaza.py").read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source)

    def test_directorate_page_registered(self):
        self.assertIn('DIRECTORATE = "Genel Müdürlük"', self.source)
        self.assertIn('self.directorate = DirectorateForm(pane, self)', self.source)
        self.assertIn('page == DIRECTORATE', self.source)

    def test_read_only_page_does_not_call_submit_or_spawn(self):
        page = next(n for n in self.tree.body
                    if isinstance(n, ast.ClassDef) and n.name == "DirectorateForm")
        names = {n.attr for n in ast.walk(page) if isinstance(n, ast.Attribute)}
        self.assertIn("preview", names)
        self.assertFalse({"save", "submit", "start", "scout", "delivery", "_spawn"} & names)

    def test_directorate_is_not_legacy_plaza(self):
        plaza = next(n for n in self.tree.body
                     if isinstance(n, ast.ClassDef) and n.name == "Plaza")
        self.assertIn("directorate", {n.attr for n in ast.walk(plaza)
                                     if isinstance(n, ast.Attribute)})


if __name__ == "__main__":
    unittest.main()
