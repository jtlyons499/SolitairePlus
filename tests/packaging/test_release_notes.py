"""Release notes must preserve Unicode and include only the requested release."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from tools import release_helpers as helpers


class ReleaseNotesTests(unittest.TestCase):
    def test_utf8_downloads_and_version_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            changelog = root / "CHANGELOG.md"
            changelog.write_text("## [Unreleased]\n\n## [0.0.8]\n### Fixes\n- A → B\n\n## [0.0.7]\n- Old entry\n", encoding="utf-8")
            with mock.patch.object(helpers, "ROOT", root), mock.patch.object(helpers, "CHANGELOG", changelog):
                helpers.cmd_write_notes("0.0.8")
            notes = (root / "release-notes.md").read_text(encoding="utf-8")
            self.assertIn("A → B", notes)
            self.assertNotIn("Old entry", notes)
            self.assertIn("/download/v0.0.8/SolitairePlus-Setup-0.0.8.exe", notes)
            self.assertIn("/download/v0.0.8/Solitaire-Windows.zip", notes)
            self.assertIn("/blob/v0.0.8/docs/INSTALLING.md", notes)

    def test_missing_version_stops(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            changelog = root / "CHANGELOG.md"
            changelog.write_text("## [0.0.7]\n- Old entry\n", encoding="utf-8")
            with mock.patch.object(helpers, "ROOT", root), mock.patch.object(helpers, "CHANGELOG", changelog):
                with self.assertRaises(SystemExit):
                    helpers.cmd_write_notes("0.0.8")
            self.assertFalse((root / "release-notes.md").exists())
