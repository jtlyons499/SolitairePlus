import unittest
from pathlib import Path


class PreviewTests(unittest.TestCase):
    def test_preview_script_present(self):
        root = Path(__file__).resolve().parents[3]
        script = root / "tools" / "preview_wild_west_hud.py"
        self.assertTrue(script.is_file())
        source = script.read_text(encoding="utf-8")
        compile(source, str(script), "exec")
        self.assertIn("draw_saloon_hud", source)


if __name__ == "__main__":
    unittest.main()
