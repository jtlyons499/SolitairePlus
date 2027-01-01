import unittest
from solitaireplus.games.poker.wild_west_engine import create_wild_west_table


class FakeHoldem:
    def __init__(self):
        self.started = False
        self.learning_store = object()
        self.career_session_rated = True
        self.rating_game_key = "texas_holdem"

    def start_session(self, opponents, stack, blind):
        assert self.learning_store is None
        assert self.career_session_rated is False
        assert self.rating_game_key == "wild_west_holdem"
        self.started = True
        self.npc_stacks = [stack] * len(opponents)
        self.player_stack = stack
        self.hand_number = 0
        self.community_cards = []
        self.dealer_index = -1
        self.pot = 0


class WildWestEngineTests(unittest.TestCase):
    def test_separate_engine_and_social_state(self):
        a = create_wild_west_table(["Buck", "Clara"], engine_factory=FakeHoldem)
        b = create_wild_west_table(["Buck", "Clara"], engine_factory=FakeHoldem)
        self.assertTrue(a.engine.started)
        self.assertIsNot(a.engine, b.engine)
        self.assertIsNot(a.controller.social, b.controller.social)
        self.assertEqual(a.controller.snapshot().npc_stacks, (1000, 1000))

    def test_ratings_and_learning_disabled(self):
        t = create_wild_west_table(["Buck"], engine_factory=FakeHoldem)
        self.assertFalse(t.engine.career_session_rated)
        self.assertIsNone(t.engine.learning_store)
        self.assertEqual(t.engine.rating_game_key, "wild_west_holdem")

    def test_invalid_inputs_do_not_start_engine(self):
        for kwargs in [dict(starting_stack=0), dict(small_blind=1000), dict(npc_ids=["same", "same"])]:
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    create_wild_west_table(["Buck", "Clara"], engine_factory=FakeHoldem, **kwargs)

    def test_no_career_imports(self):
        import inspect
        from solitaireplus.games.poker import wild_west_engine
        source = inspect.getsource(wild_west_engine)
        self.assertNotIn("from solitaireplus.games.poker import holdem_screen", source)

if __name__ == "__main__":
    unittest.main()
