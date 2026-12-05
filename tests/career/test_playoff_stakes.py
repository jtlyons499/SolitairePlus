import unittest
from types import SimpleNamespace
from solitaireplus.career import poker_playoffs as p


class PlayoffStakesTests(unittest.TestCase):
    def test_all_stakes(self):
        for r, expected in enumerate([(25000,125,250)]*2 + [(50000,250,500)]*4 + [(100000,500,1000),(250000,1250,2500)], 1):
            self.assertEqual(p.round_stakes(r), expected)
            self.assertEqual(expected[0] // expected[2], 100)
            game = SimpleNamespace(playoff_round=r,npcs=[{}]*4,rating_seen_hands=set(),rating_final_stacks=None)
            self.assertEqual(p.settled_stacks(game), (0,expected[0],[expected[0]]*4))

    def test_profit_and_rewards(self):
        for r in range(1,9):
            chips = p.round_stakes(r)[0]
            active = p.begin_attempt({'round':r}, 100)
            progress, result = p.finish_attempt(active,100,p.hand_limits(r)[0],2*chips,[chips,chips,chips,0],voluntary=True)
            self.assertEqual(result['profit'],chips)
            self.assertEqual(result['bonus_cash'],p.round_rewards(r)[0])
            self.assertEqual(progress['round'],r+1 if r < 8 else 1)
            with self.assertRaises(ValueError):
                p.evaluate_attempt(1, chips+1, [chips]*4, round_number=r)

    def test_final_sweep(self):
        active=p.begin_attempt({'round':8},100)
        _, result=p.finish_attempt(active,100,12,1250000,[0]*4)
        self.assertEqual(result['profit'],1000000)
        self.assertEqual(result['bonus_cash'],500000)
