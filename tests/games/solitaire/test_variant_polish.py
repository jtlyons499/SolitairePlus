import unittest
from solitaireplus.games.solitaire.variants import VariantBoard, pause_round, resume_round, round_elapsed_ms
from types import SimpleNamespace
from solitaireplus.app.settings import DIFFICULTY_RULES, solitaire_difficulty_description
from solitaireplus.games.solitaire.card import Card

def card(rank,suit='Hearts',up=True):
    c=Card(suit,rank); c.face_up=up; return c

class VariantInteractionTests(unittest.TestCase):
    def test_select_without_destination(self):
        b=VariantBoard('yukon'); b.tableau=[[card('7'),card('3')],[],[],[],[],[],[]]
        self.assertTrue(b.movable(('t',0,0)))
        self.assertFalse(any(src==('t',0,0) for src,_ in b.legal_moves()))
        self.assertFalse(b.move(('t',0,0),('t',1)))
        self.assertFalse(b.movable(('t',0,-1)))
        b.tableau[0][0].face_up=False
        self.assertFalse(b.movable(('t',0,0)))
        self.assertTrue(b.movable(('t',0,1)))

    def test_stalactites_exposed_only(self):
        b=VariantBoard('stalactites'); b.tableau[0]=[card('3'),card('4')]
        self.assertFalse(b.movable(('t',0,0)))
        self.assertTrue(b.movable(('t',0,1)))
        self.assertFalse(b.movable(('f',0,0)))
        b.reserve[0]=[card('A')]
        self.assertTrue(b.movable(('r',0,0)))

    def test_pause_clock(self):
        g=SimpleNamespace(variant_board=object(),round_start_ticks=1000)
        pause_round(g,3000); pause_round(g,5000)
        self.assertEqual(round_elapsed_ms(g,9000),2000)
        resume_round(g,9000); resume_round(g,10000)
        self.assertEqual(round_elapsed_ms(g,10000),3000)
        pause_round(g,11000)
        self.assertEqual(round_elapsed_ms(g,14000),4000)
        g.variant_board=None
        self.assertEqual(round_elapsed_ms(g,14000),7000)

    def test_difficulty_descriptions(self):
        for key,rules in DIFFICULTY_RULES.items():
            self.assertEqual(solitaire_difficulty_description(key)[-1],f'{rules["reward_multiplier"]:.2f}x rewards')
        self.assertIn('Shuffling',solitaire_difficulty_description('easy'))
        self.assertIn('No hints',solitaire_difficulty_description('extreme'))


class VariantHintTests(unittest.TestCase):
    def test_hint_prefers_foundation_and_preserves_board(self):
        b=VariantBoard('yukon'); b.tableau=[[card('A')],[card('3')],[card('4','Spades')],[],[],[],[]]
        before=b.position_key(b.snapshot())
        hint=b.suggest_move()
        self.assertEqual(hint[0],('t',0,0)); self.assertEqual(hint[1][0],'f')
        self.assertEqual(before,b.position_key(b.snapshot())); self.assertEqual(b.moves,0); self.assertEqual(b.history,[])
    def test_hint_avoids_reversal(self):
        b=VariantBoard('yukon'); b.tableau=[[card('4','Spades'),card('3')],[card('4','Clubs')],[],[],[],[],[]]
        self.assertTrue(b.move(('t',0,1),('t',1)))
        self.assertIn((('t',1,1),('t',0)),b.legal_moves())
        self.assertIsNone(b.suggest_move())
    def test_hint_avoids_empty_column_relocation(self):
        b=VariantBoard('yukon'); b.tableau=[[card('K')],[],[],[],[],[],[]]
        self.assertIsNone(b.suggest_move())
    def test_hint_stalactites_prefers_foundation_to_reserve(self):
        b=VariantBoard('stalactites',2); b.tableau=[[card('3')]]+[[] for _ in range(7)]; b.foundations=[[card('A')],[card('4')],[card('5')],[card('6')]]
        self.assertEqual(b.suggest_move(),(('t',0,0),('f',0)))
