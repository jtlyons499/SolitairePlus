import random
import unittest
from solitaireplus.games.poker import holdem_equity as e

class RangeTests(unittest.TestCase):
    def test_round_budgets(self):
        self.assertEqual([e.playoff_budget(i) for i in range(1,9)], [96,96,128,128,192,192,256,256])

    def test_blind_not_raise(self):
        self.assertEqual(e.range_pressure(250,250,False,'preflop'),0)
        self.assertGreater(e.range_pressure(1000,250,True,'preflop'),e.range_pressure(1000,250,False,'preflop'))

    def test_range_bias(self):
        deck=[(r,s) for r in range(2,15) for s in 'abcd']
        def mean(pressure):
            rng=random.Random(17)
            return sum(e.holding_quality(e.sample_holding(deck,(),pressure,rng),()) for _ in range(4000))/4000
        self.assertGreater(mean(.85),mean(0))

    def test_royal_ties(self):
        board=[{'rank':r,'suit':'Spades'} for r in ('10','J','Q','K','A')]
        hole=[{'rank':'2','suit':'Clubs'},{'rank':'3','suit':'Clubs'}]
        self.assertAlmostEqual(e.estimate_equity(hole,board,4,32,random.Random(9),ranges=[.8]*4),.2)

    def test_unknown_cards_only(self):
        hole=[{'rank':'A','suit':'Clubs'},{'rank':'A','suit':'Hearts'}]
        a=e.estimate_equity(hole,[],2,64,random.Random(8),ranges=[.8,.2])
        self.assertEqual(a,e.estimate_equity(hole,[],2,64,random.Random(8),ranges=[.8,.2]))
        self.assertTrue(0<=a<=1)


class TournamentStrategyTests(unittest.TestCase):
    def test_secure_leader(self):
        c={'stack':50000,'pot':10000,'amount_to_call':10000,'minimum_open_bet':250}
        d=e.tournament_decision({'action':'call'},c,.50,8,49,[50000,30000,20000,15000,10000],0)
        self.assertEqual(d['action'],'fold')
        self.assertEqual(e.tournament_decision({'action':'call'},c,.95,8,49,[50000,30000,20000,15000,10000],0)['action'],'call')

    def test_trailing_value(self):
        c={'stack':20000,'pot':10000,'amount_to_call':0,'can_raise':True,'current_bet':0}
        self.assertEqual(e.tournament_decision({'action':'check'},c,.75,8,49,[20000,50000,30000,15000,10000],0)['action'],'bet')
        self.assertEqual(e.tournament_decision({'action':'check'},c,.75,8,10,[20000,50000,30000,15000,10000],0)['action'],'check')


class CheapCallTests(unittest.TestCase):
    def test_small_postflop_call(self):
        c={'stage':'flop','stack':25000,'pot':3000,'amount_to_call':250,'minimum_open_bet':250}
        self.assertEqual(e.refine_decision({'action':'fold'},c,.14)['action'],'call')
        self.assertEqual(e.refine_decision({'action':'fold'},c,.02)['action'],'fold')
        c['amount_to_call']=3000
        self.assertEqual(e.refine_decision({'action':'fold'},c,.14)['action'],'fold')
        c.update(amount_to_call=250,equity_sidepot_risk=True)
        self.assertEqual(e.refine_decision({'action':'fold'},c,.14)['action'],'fold')

    def test_short_stack_not_loosened(self):
        c={'stage':'flop','stack':500,'pot':3000,'amount_to_call':250,'minimum_open_bet':250}
        self.assertEqual(e.refine_decision({'action':'fold'},c,.14)['action'],'fold')
