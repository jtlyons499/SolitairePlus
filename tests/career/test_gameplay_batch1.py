import unittest
from types import SimpleNamespace
from solitaireplus.career import rating_events, ratings
from solitaireplus.career.events import press_interview


class GameplayBatch1Tests(unittest.TestCase):
    def test_profit_and_loss_guardrails(self):
        request = rating_events._player_poker_rating_request
        self.assertEqual(request(0, 1000, 1000), 0)
        self.assertGreaterEqual(request(-48, 1000, 1000), -3)
        self.assertGreaterEqual(request(-48, 0, 1000), -50)
        self.assertGreater(request(0, 1100, 1000), 10)
        self.assertGreater(request(0, 4000, 1000), request(0, 2000, 1000))

    def test_table_clear_once_from_completed_snapshot(self):
        opponents = [{"id": str(i), "skill_tier": "mid"} for i in range(3)]
        game = SimpleNamespace(npcs=opponents, starting_stack=1000,
                               rating_seen_hands={1, 2}, rating_final_stacks=[4000, 0, 0, 0],
                               player_stack=0, npc_stacks=[1000, 1000, 2000])
        bundle = ratings.make_player_rating_bundle()
        states = {npc["id"]: {"ratings": ratings.make_player_rating_bundle()} for npc in opponents}
        results = {}
        raw, _ = rating_events._poker_standings_deltas([1000]*4, game.rating_final_stacks, 2)
        ordinary = rating_events._player_poker_rating_request(raw[0], 4000, 1000)
        change = rating_events.settle_poker_session(bundle, results, states, "texas_holdem", game)
        self.assertGreaterEqual(change, round(ordinary) + 50)
        self.assertEqual(rating_events.settle_poker_session(bundle, results, states, "texas_holdem", game), 0)

    def test_high_stakes_clear_refreshes_completed_snapshot(self):
        opponents = [{"id": str(i), "skill_tier": "mid"} for i in range(5)]
        game = SimpleNamespace(npcs=opponents, starting_stack=2_000_000,
                               rating_seen_hands={1},
                               rating_final_stacks=[1_800_000, 2_200_000, 2_000_000,
                                                    2_000_000, 2_000_000, 2_000_000],
                               hand_number=2, hand_complete=True,
                               player_stack=12_000_000, npc_stacks=[0]*5)
        self.assertTrue(rating_events.record_poker_showdown(game))
        bundle = ratings.make_player_rating_bundle()
        states = {npc["id"]: {"ratings": ratings.make_player_rating_bundle()} for npc in opponents}
        results = {}
        change = rating_events.settle_poker_session(bundle, results, states, "texas_holdem", game)
        self.assertGreater(change, 0)
        self.assertEqual(game.session_rating_net, 10_000_000)
        self.assertEqual(rating_events.settle_poker_session(bundle, results, states, "texas_holdem", game), 0)

    def test_interview_rank_scales_both_signs(self):
        for appeal in (1.2, -0.8):
            answer = ("answer", 10, appeal)
            heat, baseline = press_interview.answer_outcome(0, answer, 1500, 1000)
            top_heat, top = press_interview.answer_outcome(0, answer, 1500, 1000, rank=1)
            _, lower = press_interview.answer_outcome(0, answer, 1500, 1000, rank=130)
            self.assertEqual(heat, top_heat)
            self.assertEqual(top > 0, baseline > 0)
            self.assertGreater(abs(top), abs(lower))
            self.assertAlmostEqual(top, baseline * 5, delta=3)
        self.assertEqual(press_interview.interview_rank_multiplier(None), 1.0)
