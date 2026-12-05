import ast
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


class WeaponScrollTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[3] / "solitaireplus/games/dead_mans_hand/game_screen.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        handler = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "handle_event")
        branches = {}
        for node in ast.walk(handler):
            if isinstance(node, ast.If):
                condition = ast.unparse(node.test)
                if condition in ("event.type == pygame.MOUSEWHEEL", "event.type == pygame.MOUSEBUTTONDOWN"):
                    branches[condition] = node
        self.wheel = compile(ast.Module(body=branches["event.type == pygame.MOUSEWHEEL"].body, type_ignores=[]), str(path), "exec")
        self.button = compile(ast.Module(body=branches["event.type == pygame.MOUSEBUTTONDOWN"].body, type_ignores=[]), str(path), "exec")
        self.game = Mock()

    def send(self, code, **fields):
        exec(code, {"event": SimpleNamespace(**fields), "dead_mans_hand_game": self.game})

    def test_scroll_up_with_legacy_duplicate(self):
        self.send(self.wheel, y=1)
        self.send(self.button, button=4)
        self.game.cycle_weapon.assert_called_once_with(-1)

    def test_scroll_down_with_legacy_duplicate(self):
        self.send(self.button, button=5)
        self.send(self.wheel, y=-1)
        self.game.cycle_weapon.assert_called_once_with(1)

    def test_horizontal_scroll_ignored(self):
        self.send(self.wheel, y=0)
        self.game.cycle_weapon.assert_not_called()

    def test_rapid_intentional_scrolls_preserved(self):
        for _ in range(3):
            self.send(self.wheel, y=-1)
        self.assertEqual(self.game.cycle_weapon.call_count, 3)

    def test_fire_and_aim_preserved(self):
        self.send(self.button, button=1)
        self.send(self.button, button=3)
        self.game.fire.assert_called_once_with()
        self.game.set_trigger_held.assert_called_once_with(True)
        self.game.set_aiming.assert_called_once_with(True)
