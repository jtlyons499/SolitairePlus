"""Debug-level launcher regression checks without starting the application."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "solitaireplus/games/dead_mans_hand"


def load_functions(path, names, env, cls=None):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    body = tree.body if cls is None else next(n.body for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls)
    nodes = [n for n in body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert len(nodes) == len(names)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), env)
    return env


class DebugLevelTests(unittest.TestCase):
    def setUp(self):
        self.game = SimpleNamespace(singleplayer_debug_selecting=True, singleplayer_debug_difficulty="Hard", singleplayer_career=True)
        self.game.start_run = Mock()
        self.game.capture_mouse = Mock()
        self.env = load_functions(BASE / "game_screen.py", {"_begin_debug_level", "_begin_difficulty"}, {
            "dead_mans_hand_game": self.game, "LEVELS": [None] * 10,
            "difficulty": SimpleNamespace(PRESETS={"Hard": (1, 1, 1, 1, 5000, 5000)}),
            "state": SimpleNamespace(career_cash=0),
        })

    def test_level_ten_starts_without_career_charge(self):
        self.assertTrue(self.env["_begin_debug_level"](9))
        self.game.start_run.assert_called_once_with(level_index=9, debug_loadout=True)
        self.game.capture_mouse.assert_called_once()
        self.assertFalse(self.game.singleplayer_career)
        self.assertFalse(self.game.singleplayer_debug_selecting)
        self.assertFalse(self.game.singleplayer_selecting)
        self.assertEqual(self.game.singleplayer_difficulty, "Hard")
        self.assertEqual(self.env["state"].career_cash, 0)

    def test_invalid_selection_does_not_start(self):
        for index in (-1, 10, None, True, 1.5):
            self.assertFalse(self.env["_begin_debug_level"](index))
        self.game.start_run.assert_not_called()
        self.assertTrue(self.game.singleplayer_debug_selecting)

    def test_normal_difficulty_still_checks_career_cash(self):
        self.assertFalse(self.env["_begin_difficulty"]("Hard"))
        self.game.start_run.assert_not_called()
        self.env["state"].career_cash = 5000
        self.assertTrue(self.env["_begin_difficulty"]("Hard"))
        self.game.start_run.assert_called_once_with()

    def test_start_run_loads_selected_level_with_full_debug_loadout(self):
        weapons = {"pistol": {"mag_size": 8}, "other": {"mag_size": 12}}
        env = load_functions(BASE / "game.py", {"start_run"}, {
            "LEVELS": [None] * 10, "WEAPON_DEFINITIONS": weapons,
            "difficulty": SimpleNamespace(magazine=lambda self, size: size),
        }, cls="DeadMansHandGame")
        g = SimpleNamespace(_load_level=Mock())
        env["start_run"](g, level_index=9, debug_loadout=True)
        g._load_level.assert_called_once_with(9, preserve_health=False)
        self.assertEqual(g.owned_weapons, set(weapons))
        self.assertEqual(g.health, 100)
        self.assertEqual(g.total_kills, 0)
        self.assertEqual(g.weapon_ammo, {"pistol": 8, "other": 12})
        g._load_level.reset_mock()
        env["start_run"](g)
        g._load_level.assert_called_once_with(0, preserve_health=False)
        self.assertEqual(g.owned_weapons, {"pistol"})

    def test_invalid_start_level_preserves_game(self):
        env = load_functions(BASE / "game.py", {"start_run"}, {"LEVELS": [None] * 10}, cls="DeadMansHandGame")
        g = SimpleNamespace(health=42)
        with self.assertRaises(ValueError):
            env["start_run"](g, level_index=10)
        self.assertEqual(vars(g), {"health": 42})
