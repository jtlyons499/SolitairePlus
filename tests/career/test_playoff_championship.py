import unittest
from solitaireplus.career import poker_playoffs as p


class ChampionshipPrizeTests(unittest.TestCase):
    def test_final_round_awards_once(self):
        active = p.begin_attempt({'round': 8}, 100)
        progress, result = p.finish_attempt(active, 100, 35, (50000) * (p.round_stakes(8)[0] // 25000),
            [x * (p.round_stakes(8)[0] // 25000) for x in [30000, 20000, 15000, 10000]], voluntary=True)
        self.assertTrue(result['champion'])
        self.assertEqual(result['bonus_cash'], 500000)
        self.assertEqual(result['bonus_fans'], 150000)
        self.assertEqual(result['profit'], 250000)
        self.assertEqual((progress['round'], progress['championships']), (1, 1))
        self.assertIsNone(p.finish_attempt(progress, 100, 35, 50000,
            [30000, 20000, 15000, 10000], voluntary=True))
        self.assertTrue(p.can_enter(p.normalize_progress(progress), 101))
        self.assertFalse(p.can_enter(progress, 100))

    def test_other_round_no_prize(self):
        active = p.begin_attempt({'round': 7}, 100)
        _, result = p.finish_attempt(active, 100, 35, (50000) * (p.round_stakes(7)[0] // 25000),
            [x * (p.round_stakes(7)[0] // 25000) for x in [30000, 20000, 15000, 10000]], voluntary=True)
        self.assertFalse(result['champion'])
        self.assertEqual((result['bonus_cash'], result['bonus_fans']), (150000, 75000))

    def test_failed_final_no_prize(self):
        active = p.begin_attempt({'round': 8}, 100)
        progress, result = p.finish_attempt(active, 100, 50, (20000) * (p.round_stakes(8)[0] // 25000),
            [x * (p.round_stakes(8)[0] // 25000) for x in [40000, 30000, 20000, 15000]])
        self.assertEqual(progress['round'], 8)
        self.assertEqual((result['bonus_cash'], result['bonus_fans']), (0, 0))
        self.assertTrue(p.can_enter(progress, 101))

    def test_early_table_sweep_awards(self):
        active = p.begin_attempt({'round': 8}, 100)
        _, result = p.finish_attempt(active, 100, 12, (125000) * (p.round_stakes(8)[0] // 25000), [x * (p.round_stakes(8)[0] // 25000) for x in [0, 0, 0, 0]])
        self.assertTrue(result['champion'])
        self.assertEqual(result['bonus_cash'], 500000)
        self.assertEqual(result['profit'], 1000000)
