import unittest
from types import SimpleNamespace
from mp_showdown import winning_card_keys, net_results, winning_cards_text


def card(rank,suit='Spades'):
    return dict(rank=rank,suit=suit)


class RecapTests(unittest.TestCase):
    def game(self):
        return SimpleNamespace(hand_complete=True, player_hand=[card('A'),card('K')],npc_hands=[[],[]],player_folded=False,npc_folded=[True,True],community_cards=[card('Q'),card('J'),card('10'),card('2','Hearts'),card('3','Clubs')],last_pot_awards=[dict(hand='Straight flush',winners=[0],payouts={0:90})],last_refunds={0:10},player_hand_contribution=40,npc_hand_contributions=[30,30])
    def test_best_five(self):
        self.assertEqual(winning_card_keys(self.game()),{('seat',0,0),('seat',0,1),('board',0),('board',1),('board',2)})
    def test_best_five_text(self):
        self.assertEqual(winning_cards_text(self.game()),"QS JS 10S AS KS")
    def test_folded_or_hidden(self):
        g=self.game();g.player_folded=True
        self.assertFalse(winning_card_keys(g))
        g.last_pot_awards[0]['winners']=[1]
        self.assertFalse(winning_card_keys(g))
    def test_uncontested_split_and_live(self):
        g=self.game();g.last_pot_awards[0]['hand']=''
        self.assertFalse(winning_card_keys(g))
        g.last_pot_awards[0].update(hand='Straight',winners=[0,1])
        self.assertFalse(winning_card_keys(g))
        g.hand_complete=False
        self.assertFalse(net_results(g))
    def test_net_and_history(self):
        nets=net_results(self.game())
        self.assertEqual(nets,{0:60,1:-30,2:-30})
        self.assertEqual(sum(nets.values()),0)
        self.assertEqual(net_results(SimpleNamespace(hand_net_results=nets)),nets)
