"""Read-only General Directorate plan preview regression tests."""
import unittest
from unittest.mock import patch

from mas.tasks import directorate


class DirectoratePreviewTests(unittest.TestCase):
    def test_catalog_is_explicit(self):
        self.assertTrue(next(c for c in directorate.CAPABILITIES if c.key == "forge").implemented)
        self.assertFalse(next(c for c in directorate.CAPABILITIES if c.key == "commerce").implemented)

    def test_academy_preview_does_not_create_tasks(self):
        with patch.object(directorate.submission, "project_key", return_value="gui-test") as check:
            result = directorate.preview("Yerel belge inceleme", "Tom Test")
        check.assert_called_once_with("Tom Test")
        self.assertFalse(result.saved)
        self.assertEqual([s.department for s in result.steps], ["Academy", "Forge", "Academy", "Teslim"])

    def test_scout_preview_does_not_fetch(self):
        with patch.object(directorate.github_source, "repository") as validate:
            result = directorate.preview("Public GitHub inceleme", "https://github.com/octocat/Hello-World")
        validate.assert_called_once()
        self.assertEqual(len(result.steps), 5)
        self.assertIn("ağ onayı 1", result.steps[0].permission)
        self.assertIn("ağ onayı 2", result.steps[1].permission)

    def test_unknown_template_rejected(self):
        with self.assertRaises(ValueError):
            directorate.preview("Otomatik ajan", "x")


if __name__ == "__main__":
    unittest.main()
