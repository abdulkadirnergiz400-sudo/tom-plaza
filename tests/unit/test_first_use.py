import io
import json
from contextlib import closing
import hashlib
import stat
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from mas.tasks import doctor as d, first_review as demo
from unit.test_executor import terminal


class FirstUse(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="İlk iş ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "requirements.txt").touch()
        self.work = self.root / d.WORK
        self.out = io.StringIO()
        for p in (patch.object(d, "ROOT", self.root), patch.object(Path, "cwd", return_value=self.root),
                  patch.object(sys, "argv", ["tom-review"]), patch.object(sys, "stdout", self.out),
                  patch.object(d.ollama, "_http")):
            self.http = p.start()
            self.addCleanup(p.stop)

    def test_rejects_vulnerable_pdf_reader(self):
        with patch.object(d.metadata, "version", side_effect={"PyYAML": "6.0", "pypdf": "6.21.4"}.__getitem__):
            self.assertFalse(d.packages())
        self.http.assert_not_called()

    def test_offline(self):
        self.assertEqual(d.main([]), 0)
        self.assertFalse(self.work.exists())
        self.assertEqual(len(list(self.root.iterdir())), 1)
        self.http.assert_not_called()
        self.assertIn("doğrulanmadı", self.out.getvalue())

    def test_wrong_root(self):
        with patch.object(Path, "cwd", return_value=self.root.parent):
            self.assertEqual(d.main([]), 1)

    def test_missing_package(self):
        with patch.object(d.metadata, "version", side_effect=d.metadata.PackageNotFoundError):
            self.assertEqual(d.main([]), 1)

    def test_legacy_terminal(self):
        buf = io.BytesIO()
        with io.TextIOWrapper(buf, encoding="cp1252", write_through=True) as stream, \
                patch.object(sys, "stdout", stream), terminal():
            self.assertEqual(demo.main(), 0)
            self.assertIn(b"manifest.json", buf.getvalue())

    def test_low_disk(self):
        with patch.object(d.shutil, "disk_usage") as usage:
            usage.return_value.free = 0
            self.assertEqual(d.main([]), 1)

    def test_no_secret_or_path(self):
        with patch.object(d.sqlite3, "connect", side_effect=PermissionError("secret " + str(self.root))):
            self.assertEqual(d.main([]), 1)
        self.assertNotIn("secret", self.out.getvalue())
        self.assertNotIn(str(self.root), self.out.getvalue())

    def check_link(self, mode, attributes):
        self.work.parent.mkdir()
        real = Path.lstat

        def stat(path):
            if path == self.work:
                from types import SimpleNamespace
                return SimpleNamespace(st_mode=mode, st_file_attributes=attributes)
            return real(path)
        with patch.object(Path, "lstat", stat):
            self.assertEqual(d.main([]), 1)
            from mas.artifacts import IntegrityError
            with self.assertRaises(IntegrityError):
                demo.prepare()

    def test_junction_attribute(self):
        self.check_link(stat.S_IFDIR, stat.FILE_ATTRIBUTE_REPARSE_POINT)

    def test_symlink(self):
        self.check_link(stat.S_IFLNK, 0)

    def test_noninteractive(self):
        with patch.object(sys.stdin, "isatty", return_value=False):
            self.assertEqual(demo.main(), 2)
            self.assertEqual(d.main(["--smoke-ollama", "qwen2.5:0.5b"]), 1)
        self.assertFalse(self.work.exists())
        self.http.assert_not_called()

    def test_cancel(self):
        with terminal("REJECT"):
            self.assertEqual(demo.main(), 1)
        self.assertFalse(list(self.work.rglob("rapor.md")))

    def test_foreign_input(self):
        demo.prepare()
        private = self.work / "inbox/demo/plan.md"
        private.write_bytes(b"secret")
        with terminal():
            self.assertEqual(demo.main(), 1)
        self.assertEqual(private.read_bytes(), b"secret")
        self.assertNotIn("secret", self.out.getvalue())

    def test_delivery_twice(self):
        with terminal():
            self.assertEqual(demo.main(), 0)
            self.assertEqual(demo.main(), 0)
        report, = self.work.rglob("rapor.md")
        self.assertIn("satır 2", report.read_text(encoding="utf8"))
        self.assertNotIn(str(self.root), self.out.getvalue())
        self.assertNotIn(str(self.root), report.with_name("manifest.json").read_text(encoding="utf8"))
        self.http.assert_not_called()
        with closing(d.sqlite3.connect(self.work / "data/tom_core.db")) as db:
            rows = db.execute("SELECT operator_hash, decision FROM operator_decisions").fetchall()
        self.assertEqual(rows, [(hashlib.sha256(demo.principal().encode()).hexdigest(), "approved")])

    def test_constrained_machine(self):
        # Simulated 4 GiB VRAM / 16 GiB RAM host: insufficient free model memory.
        self.http.side_effect = [{"models": [{"name": "qwen2.5:0.5b", "digest": "a" * 64}]},
                                 OSError("out of memory on private GPU")]
        with terminal(), patch("builtins.input", return_value="ONAY"):
            self.assertEqual(d.main(["--smoke-ollama", "qwen2.5:0.5b"]), 1)
        self.assertEqual(self.http.call_count, 2)
        self.assertNotIn("private GPU", self.out.getvalue())
        with terminal():
            self.assertEqual(demo.main(), 0)
        self.assertEqual(self.http.call_count, 2)

    def test_tags(self):
        self.http.return_value = {"models": [{"name": "secret"}, {"name": "qwen2.5:0.5b",
                                                                 "digest": "a" * 64}]}
        self.assertEqual(d.main(["--check-ollama"]), 0)
        self.assertEqual(self.http.call_count, 1)
        self.assertEqual(self.http.call_args.args[:3], ("127.0.0.1", "/api/tags", None))
        self.assertNotIn("secret", self.out.getvalue())
        self.assertIn("doğrulanmadı", self.out.getvalue())

    def test_refuse_model(self):
        with terminal():
            self.assertEqual(d.main(["--smoke-ollama", "qwen2.5:0.5b"]), 1)
            self.assertEqual(d.main(["--smoke-ollama", "private"]), 1)
        self.http.assert_not_called()

    def test_small_model_bounded_request(self):
        model = "qwen2.5:0.5b"
        self.http.side_effect = [{"models": [{"name": model, "digest": "a" * 64}]},
                                 {"model": model, "done": True, "message": {"role": "assistant",
                                  "content": '{"check":"scope","source":"inventory"}'}}]
        with terminal(), patch("builtins.input", return_value="ONAY"):
            self.assertEqual(d.main(["--smoke-ollama", model]), 0)
        payload = json.loads(self.http.call_args.args[2])
        self.assertEqual(payload["options"]["num_ctx"], 1024)
        self.assertEqual(payload["keep_alive"], 0)
        self.assertIn("doğrulandı", self.out.getvalue())

    def test_model_unavailable(self):
        self.http.side_effect = TimeoutError("secret")
        with terminal(), patch("builtins.input", return_value="ONAY"):
            self.assertEqual(d.main(["--smoke-ollama", "qwen2.5:0.5b"]), 1)
        self.assertNotIn("secret", self.out.getvalue())
        self.assertIn("doğrulanmadı", self.out.getvalue())
