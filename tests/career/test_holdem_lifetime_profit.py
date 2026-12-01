"""Lifetime Hold'em cash-out accounting, separate from hand winnings."""
import unittest
from solitaireplus.profile import achievements


class HoldemLifetimeProfitTests(unittest.TestCase):
    def setUp(self):
        self.state = achievements.make_default_achievement_state()

    def cash_out(self, net):
        self.state, unlocked = achievements.record_event(
            self.state, "holdem_career_cash_out", net=net)
        return [item["id"] for item in unlocked]

    def test_signed_net_and_separate_totals(self):
        self.cash_out(-3_000_000)
        self.cash_out(10_000_000)
        self.cash_out(0)
        stats = self.state["stats"]
        self.assertEqual(stats["holdem_lifetime_net_profit"], 7_000_000)
        self.assertEqual(stats["holdem_lifetime_gross_profit"], 10_000_000)
        self.assertEqual(stats["holdem_lifetime_losses"], 3_000_000)
        self.assertEqual(stats["holdem_largest_session_profit"], 10_000_000)
        self.assertEqual(stats["holdem_lifetime_sessions"], 3)

    def test_threshold_and_permanent_unlock(self):
        self.cash_out(29_000_000)
        self.cash_out(-1_000_000)
        self.assertNotIn("holdem_30m_profit", self.state["unlocked"])
        self.assertIn("holdem_30m_profit", self.cash_out(2_000_000))
        self.cash_out(-5_000_000)
        self.assertIn("holdem_30m_profit", self.state["unlocked"])
        self.assertNotIn("holdem_30m_profit", self.cash_out(6_000_000))

    def test_old_pot_stats_not_retroactive(self):
        self.state = achievements.normalize_achievement_state(
            {"unlocked": [], "stats": {"holdem_total_winnings": 90_000_000}})
        self.assertNotIn("holdem_30m_profit", [item["id"] for item in
                         achievements.evaluate_unlocks(self.state)])
        self.cash_out(100)
        self.assertEqual(self.state["stats"]["holdem_lifetime_net_profit"], 100)
        self.assertEqual(self.state["stats"]["holdem_total_winnings"], 90_000_000)

    def test_progress_displays_signed_dollars(self):
        definition = achievements.get_definition("holdem_30m_profit")
        self.cash_out(-1000)
        self.assertEqual(achievements.get_progress_text(definition, self.state),
                         "-$1,000 / $30,000,000")

    def test_normalization_preserves_new_stats(self):
        self.cash_out(2_500_000)
        self.assertEqual(achievements.normalize_achievement_state(self.state), self.state)

    def test_hand_winnings_do_not_count_as_session_profit(self):
        self.state, _ = achievements.record_event(
            self.state, "holdem_hand_win", winnings=50_000_000)
        self.assertEqual(self.state["stats"].get("holdem_lifetime_net_profit", 0), 0)
        self.assertNotIn("holdem_30m_profit", self.state["unlocked"])


if __name__ == "__main__":
    unittest.main()
