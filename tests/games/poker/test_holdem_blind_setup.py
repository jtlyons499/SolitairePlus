import unittest
from solitaireplus.games.poker.holdem import TexasHoldemGame
from solitaireplus.games.poker.holdem_ui_options import HoldemSetup

NPCS = [{"id": "one", "name": "One", "skill_tier": "mid"}, {"id": "two", "name": "Two", "skill_tier": "mid"}]


class BlindSetupTests(unittest.TestCase):
    def test_fixed_default_and_session_reset(self):
        game = TexasHoldemGame()
        game.start_session(NPCS, 600000, 6000)
        self.assertTrue(game.configure_blinds(5, 2))
        game.start_session(NPCS, 600000, 6000)
        self.assertEqual(game.blind_interval, 0)
        game.hand_number = 6
        self.assertFalse(game._advance_blind_level())
        self.assertEqual((game.small_blind, game.big_blind), (6000, 12000))

    def test_new_hand_increases_only_on_boundary(self):
        game = TexasHoldemGame()
        game.start_session(NPCS, 600000, 6000)
        self.assertTrue(game.configure_blinds(5, 2))
        self.assertTrue(game.start_hand())
        self.assertEqual(game.hands_until_blind_increase(), 5)
        self.assertFalse(game.configure_blinds(10, 1.5))
        # Set up the end of hand five with the original stacks; start_hand is the real deal path.
        game.hand_number = 5
        game.hand_complete = True
        game.player_stack = 600000
        game.npc_stacks = [600000, 600000]
        self.assertEqual(game.hands_until_blind_increase(), 1)
        self.assertTrue(game.start_hand())
        self.assertEqual((game.hand_number, game.small_blind, game.big_blind), (6, 12000, 24000))
        self.assertEqual(game.hands_until_blind_increase(), 5)
        self.assertEqual(game.player_stack + sum(game.npc_stacks) + game.pot, 1800000)

    def test_rounding_cap_and_validation(self):
        game = TexasHoldemGame()
        game.start_session(NPCS, 1000, 5)
        self.assertFalse(game.configure_blinds(True, 2))
        self.assertFalse(game.configure_blinds(5, True))
        self.assertTrue(game.configure_blinds(5, 1.25))
        game.hand_number = 6
        game._advance_blind_level()
        self.assertEqual(game.small_blind, 7)
        game.small_blind = 90_000_000
        game._advance_blind_level()
        self.assertEqual(game.small_blind, 100_000_000)
        self.assertIsNone(game.hands_until_blind_increase())
        self.assertIsNone(HoldemSetup.amount("9999999999"))
        self.assertIsNone(HoldemSetup.amount("-1"))
        setup = HoldemSetup()
        self.assertEqual(setup.values(600000), (600000, 6000, 0, 2.0))
        setup.blind = "6000"
        self.assertEqual(setup.values(800000), (800000, 6000, 0, 2.0))
