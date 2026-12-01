import unittest
from unittest.mock import patch
from solitaireplus.games.cards import score_four
from solitaireplus.profile import achievements


class ScoreFourTimedTests(unittest.TestCase):
    def test_record_improves_only(self):
        state = achievements.make_default_achievement_state()
        self.assertTrue(achievements.record_score_four_time(state, "easy", 42.5))
        self.assertFalse(achievements.record_score_four_time(state, "easy", 50))
        self.assertFalse(achievements.record_score_four_time(state, "easy", 42.5))
        self.assertTrue(achievements.record_score_four_time(state, "easy", 40))
        self.assertEqual(achievements.score_four_best_ms(state, "easy"), 40000)

    def test_records_independent_and_persist_through_normalization(self):
        state = achievements.make_default_achievement_state()
        for difficulty in ("easy", "standard", "difficult", "extreme"):
            self.assertTrue(achievements.record_score_four_time(state, difficulty, 100))
            self.assertTrue(achievements.record_score_four_time(state, difficulty, 60, True))
        state = achievements.normalize_achievement_state(state)
        for difficulty in ("easy", "standard", "difficult", "extreme"):
            self.assertEqual(achievements.score_four_best_ms(state, difficulty), 100000)
            self.assertEqual(achievements.score_four_best_ms(state, difficulty, True), 60000)

    def test_invalid_times(self):
        state = achievements.make_default_achievement_state()
        for value in (0, -1, float("nan"), float("inf")):
            self.assertFalse(achievements.record_score_four_time(state, "easy", value))
        self.assertIsNone(achievements.score_four_best_ms(state, "easy"))

    def test_clock_stops_between_puzzles_and_on_completion(self):
        game = score_four.ScoreFourGame()
        game.start_solo_session("easy", timed=True)
        game.puzzle_start_time = 100
        self.assertEqual(game.timed_seconds(now=112), 12)
        game.timed_elapsed = 12
        game.round_complete = True
        self.assertEqual(game.timed_seconds(now=150), 12)
        game.round_complete = False
        game.puzzle_start_time = 150
        self.assertEqual(game.timed_seconds(now=155), 17)
        game.timed_elapsed = 17
        game.session_complete = True
        self.assertEqual(game.timed_seconds(now=200), 17)

    def test_hint_flag_survives_next_board_and_resets_next_run(self):
        game = score_four.ScoreFourGame()
        game.start_solo_session("easy", timed=True)
        with patch.object(game, "solo_hint_available", return_value=True), patch.object(game, "get_hint_step", return_value="Hint"):
            self.assertTrue(game.request_solo_hint())
        game.new_puzzle()
        self.assertTrue(game.timed_assisted)
        game.start_solo_session("easy", timed=True)
        self.assertFalse(game.timed_assisted)
        game.start_solo_session("easy")
        self.assertFalse(game.timed_run)
        self.assertEqual(game.timed_seconds(), 0)


if __name__ == "__main__":
    unittest.main()
