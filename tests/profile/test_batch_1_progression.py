"""Focused, asset-free tests for career XP and DMH reward balancing."""
import ast
import contextlib
import io
from pathlib import Path
from types import SimpleNamespace
import unittest

from solitaireplus.games.dead_mans_hand import difficulty

ROOT = Path(__file__).resolve().parents[2]


def load_functions(path, names, env):
    # Exercise production functions without booting Pygame or loading assets.
    tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
    nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef)
             and node.name in names]
    assert {node.name for node in nodes} == set(names)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), env)


def read_constant(path, name):
    tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise AssertionError(name)


class ProgressionTests(unittest.TestCase):
    def make_env(self, level, xp=None):
        thresholds = read_constant("solitaireplus/app/settings.py", "LEVEL_XP_THRESHOLDS")
        state = SimpleNamespace(player_level=level,
                                player_xp=thresholds[level] if xp is None else xp,
                                player_xp_to_next=thresholds.get(level+1),
                                player_solitaire_points=0, current_game_mode="free",
                                level_up_queue=[], free_play_snapshot={})
        env = dict(state=state, LEVEL_XP_THRESHOLDS=thresholds,
                   GAME_XP_VALUES=read_constant("solitaireplus/profile/leveling.py", "GAME_XP_VALUES"),
                   unlock_rewards_for_level=lambda level: [("test", level)],
                   game_globals=SimpleNamespace(game_namespace=lambda: {}))
        load_functions("solitaireplus/profile/leveling.py",
                       {"add_player_xp", "get_level_from_xp", "get_next_level_xp",
                        "award_game_xp", "apply_round_rewards"}, env)
        return env

    def test_all_level_bands(self):
        for level, expected in [(1,100), (12,100), (13,125), (20,125),
                                (21,150), (30,150), (31,175), (40,175),
                                (41,200), (49,200), (50,200)]:
            with self.subTest(level=level):
                env = self.make_env(level)
                before = env["state"].player_xp
                result = env["add_player_xp"](100)
                self.assertEqual(result["xp_added"], expected)
                self.assertEqual(env["state"].player_xp, before + expected)

    def test_existing_level_and_zero_or_negative_grant(self):
        env = self.make_env(40, 50000)
        for amount in (0, -100):
            self.assertEqual(env["add_player_xp"](amount)["xp_added"], 0)
            self.assertEqual(env["state"].player_level, 40)
            self.assertEqual(env["state"].player_xp, 50000)

    def test_crossing_level_12_uses_original_rate(self):
        env = self.make_env(12, 3390)
        result = env["add_player_xp"](100)
        self.assertEqual(result["xp_added"], 100)
        self.assertEqual(result["level_ups"], [13])
        self.assertEqual(env["add_player_xp"](100)["xp_added"], 125)

    def test_multiple_unlocks_and_level_cap(self):
        env = self.make_env(48)
        result = env["add_player_xp"](5000)
        self.assertEqual(result["level_ups"], [49, 50])
        self.assertEqual(result["unlocked_items"], [("test", 49), ("test", 50)])
        self.assertIsNone(env["state"].player_xp_to_next)

    def test_debug_grants_exact(self):
        env = self.make_env(42)
        self.assertEqual(env["add_player_xp"](1000, boost=False)["xp_added"], 1000)
        env["leveling"] = SimpleNamespace(add_player_xp=env["add_player_xp"])
        load_functions("solitaireplus/debug/actions.py", {"debug_add_levels"}, env)
        self.assertEqual(env["debug_add_levels"](1), 43)
        self.assertEqual(env["state"].player_xp, env["LEVEL_XP_THRESHOLDS"][43])

    def test_round_recap_matches_award_but_points_unchanged(self):
        env = self.make_env(45)
        data = {"xp_earned": 100}
        with contextlib.redirect_stdout(io.StringIO()):
            result = env["apply_round_rewards"](data)
        self.assertEqual(data["xp_earned"], 200)
        self.assertEqual(result["xp_added"], 200)
        self.assertEqual(data["sp_earned"], 50)
        self.assertEqual(env["state"].player_solitaire_points, 50)

    def test_other_game_xp_return_value(self):
        env = self.make_env(45)
        self.assertEqual(env["award_game_xp"]("texas_holdem", won=True), 250)


class DMHRewardsTests(unittest.TestCase):
    def test_all_penalties_and_full_victory_rewards(self):
        for name, stake, gross in (("Easy",1000,3000), ("Medium",1500,4000),
                                   ("Hard",5000,15000), ("Nightmare",15000,50000)):
            with self.subTest(difficulty=name):
                self.assertEqual(difficulty.PRESETS[name][4:], (stake, gross))
                self.assertEqual(difficulty.payout(name, True), gross)
                self.assertEqual(difficulty.payout(name, False), -stake)

    def test_nightmare_affordability_and_practice(self):
        game = SimpleNamespace(singleplayer_career=True, start_run=lambda: None,
                               capture_mouse=lambda: None, prototype_complete=True)
        state = SimpleNamespace(career_cash=14999)
        env = dict(difficulty=difficulty, dead_mans_hand_game=game, state=state)
        load_functions("solitaireplus/games/dead_mans_hand/game_screen.py",
                       {"_begin_difficulty", "_capture_result"}, env)
        self.assertFalse(env["_begin_difficulty"]("Nightmare"))
        state.career_cash = 15000
        self.assertTrue(env["_begin_difficulty"]("Nightmare"))
        self.assertEqual(state.career_cash, 15000)  # settlement occurs at exit
        self.assertEqual(env["_capture_result"](), 50000)
        game.singleplayer_career = False
        state.career_cash = 0
        self.assertTrue(env["_begin_difficulty"]("Nightmare"))
        self.assertEqual(env["_capture_result"](), 0)


if __name__ == "__main__":
    unittest.main()
