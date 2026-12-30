"""Batch 15.2.2 harness invariants: isolated, reproducible, diagnostic only."""
import unittest
from tools.poker_ai_behavior_report import (
    BUY_IN, CAREER_CASH, build_context, evaluate, scenarios, summarize,
)
from solitaireplus.games.poker.npc_inputs import career_wealth_pressure


class PokerBehaviorHarnessTests(unittest.TestCase):
    def test_wealth_signals(self):
        self.assertEqual(career_wealth_pressure(2000, BUY_IN), -1)
        self.assertEqual(career_wealth_pressure(10000, BUY_IN), 0)
        self.assertEqual(career_wealth_pressure(100000, BUY_IN), 1)
        self.assertEqual(len(CAREER_CASH), 3)

    def test_scenarios_are_complete_and_distinct(self):
        cases = list(scenarios())
        self.assertEqual(len(cases), 972)
        self.assertEqual(len({tuple(c.values()) for c in cases}), 972)

    def test_isolated_context_and_legality(self):
        for case in scenarios():
            context = build_context(case)
            self.assertNotIn("opponent_reads", context)
            self.assertNotIn("player_hand", context)
            result = evaluate(case, trials=2)
            self.assertEqual(result["illegal_decisions"], 0, case)
            self.assertAlmostEqual(sum(result[k + "_pct"] for k in
                                       ("check", "bet", "call", "fold", "raise")), 100)

    def test_reproducible_seed_and_unmutated_context(self):
        case = next(scenarios())
        before = build_context(case)
        self.assertEqual(evaluate(case, trials=25, seed=21),
                         evaluate(case, trials=25, seed=21))
        self.assertEqual(build_context(case), before)

    def test_summary_grouping(self):
        rows = [evaluate(case, trials=2) for case in scenarios()]
        groups = summarize(rows)
        self.assertEqual(len(groups), 9)
        self.assertTrue(all(group["scenarios"] == 108 for group in groups))


if __name__ == "__main__":
    unittest.main()
