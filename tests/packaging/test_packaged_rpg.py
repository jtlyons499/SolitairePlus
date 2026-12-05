import tempfile
import unittest
from pathlib import Path
from solitaireplus.games.silver_spring_rpg.release_check import missing_assets, REQUIRED_ASSETS

ROOT = Path(__file__).resolve().parents[2]


class PackagedRPGTests(unittest.TestCase):
    def test_runtime_assets_exist(self):
        self.assertEqual(missing_assets(ROOT / "assets" / "silver_spring_rpg"), [])

    def test_missing_and_empty_assets(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertEqual(set(missing_assets(root)), set(REQUIRED_ASSETS))
            name = REQUIRED_ASSETS[0]
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
            self.assertIn(name, missing_assets(root))
            path.write_bytes(b"x")
            self.assertNotIn(name, missing_assets(root))

    def test_build_wiring(self):
        spec = (ROOT / "SolitairePlus.spec").read_text(encoding="utf-8")
        self.assertIn("collect_submodules('solitaireplus')", spec)
        self.assertIn("(str(project / 'assets'), 'assets')", spec)
        for path in ("build_release.ps1", ".github/workflows/release-windows.yml"):
            self.assertIn("tools/check_packaged_rpg.py", (ROOT / path).read_text(encoding="utf-8"))
