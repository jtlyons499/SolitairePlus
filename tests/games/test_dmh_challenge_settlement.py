"""Exercise the singleplayer settlement and final room logic without game assets."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from solitaireplus.games.dead_mans_hand import difficulty

ROOT = Path(__file__).resolve().parents[2]
DMH = ROOT / "solitaireplus/games/dead_mans_hand"


def function_from(path, name, namespace):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), namespace)
    return namespace[name]


class ChallengeSettlementTests(unittest.TestCase):
    def test_full_reward_and_penalty(self):
        for name, loss, reward in (("Easy",1000,3000), ("Medium",1500,4000),
                                   ("Hard",5000,15000), ("Nightmare",15000,50000)):
            self.assertEqual(difficulty.payout(name, True), reward)
            self.assertEqual(difficulty.payout(name, False), -loss)
        self.assertEqual(difficulty.cash_text(50000), "+$50,000")
        self.assertEqual(difficulty.cash_text(-15000), "-$15,000")

    def test_capture_caches_outcome_and_practice_is_free(self):
        game = SimpleNamespace(singleplayer_result=None, singleplayer_career=True,
                               singleplayer_difficulty="Medium", prototype_complete=True)
        capture = function_from(DMH / "game_screen.py", "_capture_result",
                                {"dead_mans_hand_game": game, "difficulty": difficulty})
        self.assertEqual(capture(), 4000)
        game.prototype_complete = False
        self.assertEqual(capture(), 4000)
        game.singleplayer_result = None
        self.assertEqual(capture(), -1500)
        game.singleplayer_result = None
        game.singleplayer_career = False
        self.assertEqual(capture(), 0)

    def test_start_requires_cover_for_penalty_but_no_debit(self):
        game = SimpleNamespace(singleplayer_career=True, start_run=Mock(), capture_mouse=Mock())
        state = SimpleNamespace(career_cash=1500)
        begin = function_from(DMH / "game_screen.py", "_begin_difficulty",
                              {"dead_mans_hand_game":game, "difficulty":difficulty, "state":state})
        self.assertFalse(begin("Hard"))
        game.start_run.assert_not_called()
        self.assertTrue(begin("Medium"))
        game.start_run.assert_called_once_with()
        self.assertEqual(state.career_cash, 1500)

    def test_final_room_marks_win_immediately_and_awards_score(self):
        tree = ast.parse((DMH / "game.py").read_text(encoding="utf-8"))
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name=="DeadMansHandGame")
        update = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name=="update")
        terminal = next(n for n in update.body if isinstance(n, ast.If)
                        and "all(" in ast.unparse(n.test) and "enemy.alive" in ast.unparse(n.test))
        step = compile(ast.Module(body=[terminal], type_ignores=[]), str(DMH/"game.py"), "exec")
        game = SimpleNamespace(game_over=False, enemies=[SimpleNamespace(alive=False)],
                               level_index=9, score=100, level_clear_timer=0.,
                               prototype_complete=False, _load_level=Mock())
        exec(step, {"self":game, "LEVELS":range(10), "dt":.1})
        self.assertTrue(game.prototype_complete)
        self.assertEqual(game.level_clear_timer, 0)
        self.assertEqual(game.score, 100+500+9*250+5000)
        game._load_level.assert_not_called()
        game.level_index=8
        game.prototype_complete=False
        exec(step, {"self":game, "LEVELS":range(10), "dt":.1})
        self.assertFalse(game.prototype_complete)
        self.assertEqual(game.level_clear_timer, 1.65)
        game._load_level.assert_not_called()
        exec(step, {"self":game, "LEVELS":range(10), "dt":1.7})
        game._load_level.assert_called_once_with(9, preserve_health=True)
