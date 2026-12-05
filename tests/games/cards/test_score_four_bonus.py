import unittest
from fractions import Fraction
from unittest.mock import patch
from solitaireplus.games.cards.score_four import ScoreFourGame, BONUS_TARGETS, check_solution
from solitaireplus.profile import achievements

class BonusTests(unittest.TestCase):
    def test_generated_puzzles_solvable(self):
        game = ScoreFourGame()
        for target in BONUS_TARGETS:
            game.start_solo_session("standard", timed=True, target=target)
            for _ in range(5):
                self.assertEqual(len(game.original_numbers), 4)
                self.assertTrue(all(1 <= n <= 10 for n in game.original_numbers))
                self.assertIsNotNone(game.solve_numbers([Fraction(n) for n in game.original_numbers]))
                game.new_puzzle()

    def test_goal_and_hint(self):
        game = ScoreFourGame()
        game.start_solo_session(target=36, timed=True)
        game.values = [Fraction(24), None, None, None]
        self.assertFalse(game.is_solved())
        game.values[0] = Fraction(36)
        self.assertTrue(game.is_solved())
        self.assertEqual(game.get_hint_step(), "Solved: 36!")
        game.original_numbers = [1, 1, 1, 1]
        game.values = [Fraction(1)] * 4
        self.assertEqual(game.get_hint_step(), "No hint: these cards can't make 36.")

    def test_fallback(self):
        game = ScoreFourGame()
        for target in BONUS_TARGETS:
            with patch("solitaireplus.games.cards.score_four.random.randint", return_value=1):
                game.start_solo_session(target=target)
            self.assertIsNotNone(game.solution)

    def test_reset_and_multiplayer_validator(self):
        game = ScoreFourGame()
        game.start_solo_session(target=12)
        game.start_solo_session()
        self.assertEqual(game.target, 24)
        game.start_solo_session(target=48)
        game.start_competitive_session()
        self.assertEqual(game.target, 24)
        self.assertFalse(check_solution([1, 1, 3, 4], [(0,"*",1),(1,"*",2),(2,"*",3)]))
        with self.assertRaises(ValueError):
            game.start_solo_session(target=99)

    def test_separate_records(self):
        state = achievements.make_default_achievement_state()
        for key in ("standard", "target_12", "target_36", "target_48", "target_100"):
            self.assertTrue(achievements.record_score_four_time(state, key, 30))
            self.assertTrue(achievements.record_score_four_time(state, key, 20, True))
            self.assertFalse(achievements.record_score_four_time(state, key, 40))
        state = achievements.normalize_achievement_state(state)
        for key in ("standard", "target_12", "target_36", "target_48", "target_100"):
            self.assertEqual(achievements.score_four_best_ms(state, key), 30000)
            self.assertEqual(achievements.score_four_best_ms(state, key, True), 20000)
