import unittest
from solitaireplus.games.poker.wild_west_engine import create_wild_west_table
from solitaireplus.games.poker.wild_west_view import build_saloon_view


class FakeEngine:
    def start_session(self, opponents, stack, blind):
        self.player_stack = stack
        self.npc_stacks = [stack] * len(opponents)
        self.hand_number = 1
        self.pot = 30
        self.community_cards = ["A", "K"]
        self.dealer_index = 0


class WildWestViewTests(unittest.TestCase):
    def setUp(self):
        self.table = create_wild_west_table(
            ["Buck", "Clara"], engine_factory=FakeEngine, npc_ids=["buck", "clara"]
        )

    def test_initial_view(self):
        view = build_saloon_view(self.table)
        self.assertEqual(view.mode, "wild_west_holdem")
        self.assertEqual(view.player_stack, 1000)
        self.assertEqual(view.npc_stacks, (1000, 1000))
        self.assertEqual(view.pot, 30)
        self.assertEqual(view.survivors, 3)

    def test_social_changes_reflected(self):
        self.table.controller.social.participants["buck"].adjust_distrust("player", 25)
        self.table.controller.social.participants["player"].adjust_mistakes(12)
        view = build_saloon_view(self.table)
        self.assertEqual(view.opponents[0].distrust_of_player, 75)
        self.assertEqual(view.player_mistakes, 12)

    def test_snapshot_not_live(self):
        old = build_saloon_view(self.table)
        self.table.engine.player_stack = 700
        self.assertEqual(old.player_stack, 1000)
        self.assertEqual(build_saloon_view(self.table).player_stack, 700)

    def test_no_career_mutation(self):
        self.assertFalse(self.table.engine.career_session_rated)
        self.assertIsNone(self.table.engine.learning_store)


if __name__ == "__main__":
    unittest.main()
