import unittest
from types import SimpleNamespace
from solitaireplus.career import poker_playoffs as p


class RetryRosterTests(unittest.TestCase):
    def setUp(self):
        self.ids=[i for row in p.ROUND_ROSTERS for i in row]
        self.base=[{'id':i,'skill_tier':'strong'} for i in self.ids]
        self.base += [{'id':f'reserve_{i}', 'skill_tier':'strong', 'playoff_reserve':True} for i in range(8)]

    def test_first_field_and_retry(self):
        initial=p.round_opponents(4,self.base,self.base,{})
        progress=p.normalize_progress({'round':4})
        rows=[{'seat':1,'status':'ADV'},{'seat':4,'status':'ADV'}]
        p.record_retry_field(progress,4,initial,rows)
        saved=p.normalize_progress(progress)
        retry=p.round_opponents(4,self.base,self.base,saved)
        self.assertEqual([retry[1]['id'],retry[2]['id']],[initial[1]['id'],initial[2]['id']])
        self.assertTrue(retry[0]['playoff_reserve'] and retry[3]['playoff_reserve'])
        self.assertEqual(len({x['id'] for x in retry}),4)
        self.assertEqual(retry,p.round_opponents(4,self.base,self.base,saved))
        self.assertEqual([x['id'] for x in p.round_opponents(5,self.base,self.base,saved)],list(p.ROUND_ROSTERS[4]))

    def test_repeated_qualifier(self):
        progress=p.normalize_progress({'round':4})
        field=p.round_opponents(4,self.base,self.base,progress)
        p.record_retry_field(progress,4,field,[{'seat':1,'status':'ADV'}])
        retry=p.round_opponents(4,self.base,self.base,progress)
        p.record_retry_field(progress,4,retry,[{'seat':1,'status':'ADV'}])
        again=p.round_opponents(4,self.base,self.base,progress)
        self.assertNotIn(again[0]['id'],{field[0]['id'],retry[0]['id']})

    def test_cashout(self):
        game=SimpleNamespace(playoff_period=100,playoff_round=1,hand_complete=True,
            rating_seen_hands=set(range(15)),rating_final_stacks=[35000,30000,25000,20000,15000],npcs=[{}]*4)
        self.assertTrue(p.can_cash_out(game))
        game.hand_complete=False
        self.assertFalse(p.can_cash_out(game))
        game.hand_complete=True; game.rating_seen_hands=set(range(14))
        self.assertFalse(p.can_cash_out(game))
        game.rating_seen_hands=set(range(15));game.rating_final_stacks=[25000,35000,30000,25000,10000]
        self.assertFalse(p.can_cash_out(game))
        game.playoff_period=None
        self.assertFalse(p.can_cash_out(game))
