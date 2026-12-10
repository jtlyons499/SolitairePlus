import unittest
from solitaireplus.games.solitaire.variants import VariantBoard
from solitaireplus.games.solitaire.card import Card

def card(rank,suit='Hearts',up=True):
    c=Card(suit,rank); c.face_up=up; return c

class VariantTests(unittest.TestCase):
    def test_yukon_deal(self):
        b=VariantBoard('yukon'); self.assertEqual([len(p) for p in b.tableau],[1,6,7,8,9,10,11]); self.assertEqual(sum(c.face_up for p in b.tableau for c in p),31)
    def test_yukon_group_and_flip(self):
        b=VariantBoard('yukon'); b.tableau[0]=[card('A',up=False),card('3'),card('9')]; b.tableau[1]=[card('4','Spades')]; self.assertTrue(b.move(('t',0,1),('t',1))); self.assertTrue(b.tableau[0][0].face_up); self.assertEqual(len(b.tableau[1]),3); self.assertTrue(b.undo()); self.assertFalse(b.tableau[0][0].face_up)
    def test_yukon_empty_and_foundation(self):
        b=VariantBoard('yukon'); b.tableau[0]=[card('K'),card('A')]; b.tableau[1]=[]; self.assertTrue(b.legal(('t',0,0),('t',1))); self.assertFalse(b.legal(('t',0,1),('t',1))); self.assertFalse(b.legal(('t',0,0),('f',0))); self.assertTrue(b.move(('t',0,1),('f',0)))
    def test_stalactites_deal(self):
        b=VariantBoard('stalactites'); self.assertEqual([len(p) for p in b.tableau],[6]*8); self.assertEqual([len(p) for p in b.foundations],[1]*4); self.assertEqual(b.reserve,[[],[]])
    def test_wrap_and_reserve(self):
        for step,rank in [(1,'K'),(2,'Q')]:
            b=VariantBoard('stalactites',step); b.foundations[0]=[card(rank)]; b.tableau[0]=[card('A','Spades')]; self.assertFalse(b.legal(('t',0,0),('t',1))); self.assertTrue(b.move(('t',0,0),('r',0))); self.assertFalse(b.legal(('r',0,0),('t',0))); self.assertFalse(b.legal(('r',0,0),('r',1))); self.assertTrue(b.move(('r',0,0),('f',0))); self.assertTrue(b.undo()); self.assertEqual(b.reserve[0][0].rank,'A')
    def test_restart_and_capacity(self):
        b=VariantBoard('stalactites'); b.foundations[0]=[card('K')]*13; b.tableau[0]=[card('A')]; self.assertFalse(b.legal(('t',0,0),('f',0))); b.restart(); self.assertEqual(len(b.foundations[0]),1); self.assertEqual(b.moves,0)
    def test_won(self):
        b=VariantBoard('stalactites'); b.foundations=[[card('A')]*13 for _ in range(4)]; self.assertTrue(b.won); self.assertEqual(b.legal_moves(),[])

class VariantStatisticsTests(unittest.TestCase):
    def test_historical_win_migration(self):
        from solitaireplus.profile.achievements import record_event
        data={'unlocked':[], 'stats':{'solitaire_wins':50}}
        data,_=record_event(data,'solitaire_win',variant='yukon',moves=90,elapsed_seconds=300)
        self.assertEqual(data['stats']['solitaire_classic_wins'],50)
        self.assertEqual(data['stats']['solitaire_yukon_wins'],1)
        self.assertEqual(data['stats']['solitaire_wins'],51)
        data,_=record_event(data,'solitaire_win',variant='yukon',moves=80,elapsed_seconds=350)
        self.assertEqual(data['stats']['solitaire_yukon_best_moves'],80)
        self.assertEqual(data['stats']['solitaire_yukon_best_elapsed_seconds'],300)
        data,_=record_event(data,'solitaire_win',moves=100,elapsed_seconds=500)
        self.assertEqual(data['stats']['solitaire_classic_wins'],51)
        self.assertEqual(data['stats']['solitaire_wins'],53)

if __name__=='__main__': unittest.main()
