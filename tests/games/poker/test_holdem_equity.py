import random
import unittest
from solitaireplus.games.poker import holdem_equity as e


def card(rank,suit):
    return {'rank':rank,'suit':suit}


class HoldemEquityTests(unittest.TestCase):
    def test_wheel(self):
        self.assertEqual(e.rank_seven([(14,'a'),(2,'b'),(3,'a'),(4,'b'),(5,'c'),(9,'c'),(10,'d')]),(4,5))

    def test_double_trips(self):
        self.assertEqual(e.rank_seven([(14,'a'),(14,'b'),(14,'c'),(13,'a'),(13,'b'),(13,'c'),(2,'d')]),(6,14,13))

    def test_royal_board_ties(self):
        board=[card(r,'Spades') for r in ('10','J','Q','K','A')]
        self.assertAlmostEqual(e.estimate_equity([card('2','Clubs'),card('3','Clubs')],board,4,16,random.Random(1)),.2)

    def test_royal_hole(self):
        board=[card('10','Spades'),card('J','Spades'),card('Q','Spades'),card('2','Hearts'),card('3','Hearts')]
        self.assertEqual(e.estimate_equity([card('K','Spades'),card('A','Spades')],board,4,32,random.Random(2)),1)

    def test_seeded_equity(self):
        hole=[card('A','Clubs'),card('A','Hearts')]
        a=e.estimate_equity(hole,[],1,128,random.Random(4))
        self.assertGreater(a,.65)
        self.assertEqual(a,e.estimate_equity(hole,[],1,128,random.Random(4)))

    def test_policy(self):
        c={'pot':100,'amount_to_call':100,'stack':1000,'stage':'river'}
        self.assertEqual(e.refine_decision({'action':'call'},c,.1)['action'],'fold')
        self.assertEqual(e.refine_decision({'action':'fold'},c,.9)['action'],'call')
        c['equity_sidepot_risk']=True
        self.assertEqual(e.refine_decision({'action':'call'},c,.1)['action'],'call')

    def test_budget(self):
        self.assertEqual(e.sample_budget({'skill_tier':'low'},{'skill_factor':.35}),0)
        self.assertEqual(e.sample_budget({'skill_tier':'elite'},{}),128)
