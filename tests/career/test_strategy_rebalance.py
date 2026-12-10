import unittest
from solitaireplus.career.ratings import reward_scale, apply_rating_change, make_player_rating_bundle
from solitaireplus.games.cards.score_four_difficulty import DIFFICULTIES
from solitaireplus.profile.achievements import record_event, evaluate_unlocks

class StrategyRebalance(unittest.TestCase):
    def test_scale(self):
        self.assertEqual(reward_scale(1099, "strategy"), 1)
        self.assertAlmostEqual(reward_scale(4000, "strategy"), .775)
        self.assertAlmostEqual(reward_scale(4000, "poker"), .85)
        self.assertEqual(reward_scale(50000, "strategy"), .1)
    def test_actual_rewards(self):
        for game, base in (("solitaire",60),("score_four",40)):
            ratings = make_player_rating_bundle(4000)
            apply_rating_change(ratings, game, base)
            self.assertAlmostEqual(ratings["strategy"], 4000+base*.775)
        ratings = make_player_rating_bundle(4000)
        apply_rating_change(ratings, "solitaire", -10)
        self.assertEqual(ratings["strategy"],3990)
    def test_difficulties(self):
        self.assertEqual([v[2] for v in DIFFICULTIES.values()], [20,40,60,100])
    def test_century(self):
        state = {"stats":{"solitaire_wins":98}, "unlocked":[]}
        state, _ = record_event(state,"solitaire_win",variant="yukon")
        self.assertNotIn("solitaire_100_wins",state["unlocked"])
        state, _ = record_event(state,"solitaire_win",variant="stalactites")
        self.assertIn("solitaire_100_wins",state["unlocked"])
        self.assertFalse(any(d["id"]=="solitaire_100_wins" for d in evaluate_unlocks(state)))
