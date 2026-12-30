import unittest
from types import SimpleNamespace
from solitaireplus.games.poker.wild_west_controller import WildWestController


class WildWestControllerTests(unittest.TestCase):
    def setUp(self):
        self.poker = SimpleNamespace(
            hand_number=2, player_stack=120, npc_stacks=[80, 90],
            pot=35, community_cards=["AS", "KS", "QS"], dealer_index=1,
        )
        self.controller = WildWestController(self.poker, "player", ["a", "b"])

    def test_snapshot_reads_existing_engine(self):
        snapshot = self.controller.snapshot()
        self.assertEqual(snapshot.player_stack, 120)
        self.assertEqual(snapshot.npc_stacks, (80, 90))
        self.assertEqual(snapshot.community_cards, ("AS", "KS", "QS"))

    def test_snapshot_is_not_live_mutable(self):
        snapshot = self.controller.snapshot()
        self.poker.npc_stacks[0] = 0
        self.assertEqual(snapshot.npc_stacks, (80, 90))

    def test_social_state_is_separate(self):
        self.controller.social.participants["player"].adjust_mistakes(30)
        self.assertEqual(self.controller.status()["mistakes"], 30)
        self.assertEqual(self.poker.player_stack, 120)

    def test_mismatched_seats_rejected(self):
        self.poker.npc_stacks = [80]
        with self.assertRaises(ValueError):
            self.controller.snapshot()

    def test_no_implicit_poker_session_start(self):
        class GuardedEngine:
            def start_session(self, *args, **kwargs):
                raise AssertionError("must not start standard career-bound session")
        controller = WildWestController(GuardedEngine(), "player", ["a"])
        self.assertEqual(controller.status()["mode"], "wild_west_holdem")


if __name__ == "__main__":
    unittest.main()
