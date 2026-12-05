import unittest
from pathlib import Path
import ast
from solitaireplus.games.silver_spring_rpg import theme

class ThemeTests(unittest.TestCase):
    def test_message_colors(self):
        self.assertEqual(theme.message_color("Lumi: Hello"), theme.DIALOGUE)
        self.assertEqual(theme.message_color("You earned 10 coins"), theme.REWARD)
        self.assertEqual(theme.message_color("Warning: danger"), theme.WARNING)
        self.assertEqual(theme.message_color("The city awaits."), theme.TEXT)

    def test_combat_wait_not_replaced(self):
        path = Path(theme.__file__).with_name("main.py")
        tree = ast.parse(path.read_text(encoding="utf-8"))
        combat = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "run_combat")
        self.assertFalse(any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "dialogue_wait" for n in ast.walk(combat)))

    def test_npc_wait_replaced(self):
        path = Path(theme.__file__).with_name("main.py")
        tree = ast.parse(path.read_text(encoding="utf-8"))
        npc = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "npc_parking_overlord")
        self.assertTrue(any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "dialogue_wait" for n in ast.walk(npc)))
