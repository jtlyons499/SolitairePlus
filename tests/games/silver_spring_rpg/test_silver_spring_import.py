import json
import unittest
from pathlib import Path
from unittest.mock import patch
from solitaireplus.games.silver_spring_rpg import paths, mind_maze

class RPGImportTests(unittest.TestCase):
    def test_assets(self):
        for name in ("img/intro.png", "img/minimap.png", "data/mind_maze_questions.json", "sfx/click.mp3"):
            self.assertTrue((paths.ASSETS / name).is_file(), name)

    def test_question_data(self):
        self.assertTrue(mind_maze.load_mind_maze_questions())

    def test_paths(self):
        self.assertEqual(paths.resolve_asset("assets/data/mind_maze_questions.json"), paths.ASSETS / "data/mind_maze_questions.json")
        with patch.dict("os.environ", {"LOCALAPPDATA": str(Path.home())}):
            self.assertEqual(paths.save_directory(), Path.home() / "SimpleSolitaire" / "SilverSpringRPG" / "saves")

if __name__ == "__main__":
    unittest.main()
