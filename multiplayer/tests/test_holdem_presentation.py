import unittest
from types import SimpleNamespace
from mp_presentation import Presentation
from holdem_layout import POT_POINT, POSITIONS


def game():
    return SimpleNamespace(hand_number=1,current_stage='preflop',player_round_bet=0,npc_round_bets=[0]*5,
        player_action_text='',npc_action_texts=['']*5,player_folded=False,npc_folded=[False]*5,
        community_cards=[],hand_complete=False,winner_indexes=[],last_resolved_pot=0,last_pot_awards=[])


class PresentationTimingTests(unittest.TestCase):
    def test_staggered_card_and_disabled_animation(self):
        p=Presentation(None);p.update(game(),100)
        self.assertEqual(p.card_position(('seat',5,1),200,300,64,90,101)[2],0)
        self.assertEqual(p.card_position(('seat',0,0),200,300,64,90,100)[2],64)
        self.assertEqual(p.card_position(('seat',5,1),200,300,64,90,1200),(200,300,64,90,False))
        p.options=SimpleNamespace(values={'animations':False,'motion':'normal'})
        self.assertEqual(p.card_position(('seat',5,1),200,300,64,90,101),(200,300,64,90,False))

    def test_fold_flag_sound_once_without_action_text(self):
        g=game();events=[];p=Presentation(None,sound=events.append);p.update(g,0)
        g.player_folded=True;p.update(g,100);p.update(g,110)
        self.assertEqual(events.count('card_move'),1)
        g.player_action_text='Folded';p.update(g,120)
        self.assertEqual(events.count('card_move'),1)

    def test_side_pot_awards_and_split_remainder(self):
        g=game();p=Presentation(None);p.update(g,0)
        g.hand_complete=True;g.winner_indexes=[0,2];g.last_resolved_pot=151
        g.last_pot_awards=[{'amount':101,'winners':[0,2],'share':50,'remainder':1}, {'amount':50,'winners':[2],'share':50,'remainder':0}]
        p.update(g,100);p.update(g,110)
        self.assertEqual([(target,amount) for _,origin,target,amount in p.flights if origin==POT_POINT],[(POSITIONS[0],51),(POSITIONS[2],100)])

    def test_partial_bet_decrease_animates_difference(self):
        g=game();p=Presentation(None);p.update(g,0)
        g.player_round_bet=100;p.update(g,100)
        g.player_round_bet=40;p.update(g,200)
        self.assertEqual(p.flights[-1][-1],60)

if __name__=='__main__':unittest.main()
