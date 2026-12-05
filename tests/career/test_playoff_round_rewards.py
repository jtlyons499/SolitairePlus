import unittest
from types import SimpleNamespace
from solitaireplus.career import poker_playoffs as p
from solitaireplus.games.poker import career_holdem_preferences as prefs


class PlayoffRoundRewardTests(unittest.TestCase):
    def test_all_rewards_and_duplicate_guard(self):
        for r, expected in enumerate(p.ROUND_REWARDS, 1):
            active = p.begin_attempt({'round': r}, 100)
            progress, result = p.finish_attempt(active, 100, p.hand_limits(r)[0], (50000) * (p.round_stakes(r)[0] // 25000),
                [x * (p.round_stakes(r)[0] // 25000) for x in [30000, 20000, 15000, 10000]], voluntary=True)
            self.assertEqual((result['bonus_cash'], result['bonus_fans'], result['rating_request']), expected[:3])
            self.assertEqual(progress['round'], r+1 if r < 8 else 1)
            self.assertEqual(result['profit'], p.round_stakes(r)[0])
            self.assertIsNone(p.finish_attempt(progress, 100, p.hand_limits(r)[0], 50000,
                [30000, 20000, 15000, 10000], voluntary=True))
            _, failed = p.finish_attempt(active, 100, 0, (25000) * (p.round_stakes(r)[0] // 25000), [x * (p.round_stakes(r)[0] // 25000) for x in [25000]*4], voluntary=True)
            self.assertEqual((failed['bonus_cash'], failed['bonus_fans'], failed['rating_request']), (0,0,expected[3]))

    def test_elimination_order_and_ties(self):
        result = {'outcome':'advanced'}
        rows = p.final_standings(['Me','A','B','C','D'], [0,65000,60000,0,0],
            {0:(5,10000),3:(4,10000),4:(3,20000)},1,result)
        self.assertEqual([row['name'] for row in rows], ['A','B','Me','C','D'])
        self.assertEqual(rows[2]['status'], 'ADV')
        rows = p.final_standings(['Me','A','B','C','D'], [25000,40000,30000,25000,5000],{},1,{'outcome':'failed'})
        self.assertEqual([row['status'] for row in rows], ['ADV','ADV','OUT','OUT','OUT'])

    def test_preferences(self):
        self.assertEqual(prefs.normalize({'speed':'fast','auto_deal':False,'table_chat':False,'popups':False}),
            {'speed':'fast','auto_deal':False,'table_chat':False,'popups':False})
        self.assertEqual(prefs.normalize({'speed':42,'auto_deal':'false'}), prefs.normalize())

    def test_news_includes_every_seat(self):
        result = {'outcome':'advanced','hands':15,'profit':0,'bonus_cash':5000}
        rows = p.final_standings(['Me','A','B','C','D'], [30000,40000,25000,20000,10000],{},1,result)
        body = p.standings_news(result, rows, 1000, 70)
        self.assertEqual(len(body.splitlines()), 7)
        self.assertIn('Me | $30,000 | ADV', body)
        self.assertIn('Rating +70', body)

    def test_bust_history(self):
        game = SimpleNamespace(npcs=[{}, {}, {}, {}], rating_seen_hands={1},
            rating_final_stacks=[35000,40000,25000,25000,0],
            playoff_pre_hand_stacks=[25000]*5, playoff_eliminations={})
        p.remember_eliminations(game)
        self.assertEqual(game.playoff_eliminations, {4:(1,25000)})
