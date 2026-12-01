"""Opening tempo is soft, personality-sensitive and opt-in."""
import unittest
from solitaireplus.games.poker import ai


class HoldemTempoTests(unittest.TestCase):
    def context(self, hand=1, duration=5):
        return {"opening_tempo_hands": duration, "opening_tempo_hand": hand,
                "stack": 10000, "minimum_open_bet": 100}

    def test_personality_and_fade(self):
        conservative = {"trait_units": {"aggressiveness": 0.1}}
        aggressive = {"trait_units": {"aggressiveness": 0.9}}
        factor = ai.opening_tempo_factor
        self.assertLess(factor(self.context(), conservative, .4),
                        factor(self.context(), aggressive, .4))
        self.assertLess(factor(self.context(), aggressive, .4),
                        factor(self.context(5), aggressive, .4))
        self.assertEqual(factor(self.context(6), aggressive, .4), 1.0)
        self.assertLess(factor(self.context(6, 10), aggressive, .4), 1.0)

    def test_strong_short_and_unconfigured_exempt(self):
        profile = {"trait_units": {"aggressiveness": .5}}
        factor = ai.opening_tempo_factor
        self.assertEqual(factor(self.context(), profile, .95), 1.0)
        self.assertEqual(factor(dict(self.context(), stack=500), profile, .4), 1.0)
        self.assertEqual(factor({}, profile, .4), 1.0)

    def test_speculative_bet_smaller(self):
        context = dict(self.context(), pot=2000, maximum_open_bet=10000)
        profile = {"bet_min": .5, "bet_max": .8, "trait_units": {"aggressiveness": .5}}
        early = ai.choose_poker_open_bet_amount(context, profile, .4)
        later = ai.choose_poker_open_bet_amount(dict(context, opening_tempo_hand=6), profile, .4)
        self.assertGreaterEqual(early, 100)
        self.assertLess(early, later)


if __name__ == "__main__":
    unittest.main()
