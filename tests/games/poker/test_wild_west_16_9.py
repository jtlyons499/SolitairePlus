"""NPC dynamics regressions: bounded arcs, settlement, and player isolation."""
import random
import unittest
from types import SimpleNamespace

from solitaireplus.games.poker.wild_west_dynamics import SaloonDrama, DramaEvent, CONFLICT_COOLDOWN
from solitaireplus.games.poker.wild_west_roster import DEFAULT_CONFIG, select_roster
from solitaireplus.games.poker.wild_west_engine import create_wild_west_table
from solitaireplus.games.poker.wild_west_dealing_engine import WildWestDealingGame
from solitaireplus.games.poker.wild_west_social import SaloonSocial


def table():
    rows=select_roster(DEFAULT_CONFIG)
    return create_wild_west_table(rows,starting_stack=2500,npc_ids=[r['id'] for r in rows],
                                 engine_factory=WildWestDealingGame)


def boundary(t,hand):
    t.engine.hand_number=hand
    t.engine.hand_complete=True


def hostile(w):
    w.relationships['ww_silas','ww_buck']=10
    w.relationships['ww_buck','ww_silas']=20


class FixedRng:
    def __init__(self,*values):
        self.values=iter(values)
    def random(self):
        return next(self.values,.99)
    def choice(self,items):
        return items[0]


class DramaTests(unittest.TestCase):
    def test_hand_boundary_and_no_frame_repetition(self):
        t=table(); w=SaloonSocial(); d=SaloonDrama(FixedRng(.99))
        hostile(w)
        t.engine.hand_number=3
        t.engine.hand_complete=False
        self.assertIsNone(d.advance(t,w))
        self.assertEqual(d.last_hand,0)
        boundary(t,3)
        self.assertEqual(d.advance(t,w).kind,'argument')
        self.assertIsNone(d.advance(t,w))
        boundary(t,4)
        self.assertEqual(d.advance(t,w).kind,'warning')
        boundary(t,5)
        self.assertEqual(d.advance(t,w).kind,'standoff')
        self.assertIsNone(d.advance(t,w))
        self.assertTrue(d.pending)
        self.assertEqual(len(d.survivors(t)),4)

    def test_repair_can_end_escalation(self):
        t=table(); w=SaloonSocial(); d=SaloonDrama(FixedRng(.99))
        hostile(w); boundary(t,3); d.advance(t,w)
        w.relationships['ww_silas','ww_buck']=45
        w.relationships['ww_buck','ww_silas']=45
        boundary(t,4)
        self.assertEqual(d.advance(t,w).kind,'stand_down')
        self.assertIsNone(d.rivalry)
        self.assertGreaterEqual(d.cooldown_until,4+CONFLICT_COOLDOWN)

    def test_npc_mediation_and_directional_alliance(self):
        t=table(); w=SaloonSocial(); d=SaloonDrama(FixedRng(.0))
        hostile(w); boundary(t,3); d.advance(t,w)
        w.relationships['ww_clara','ww_buck']=80
        w.relationships['ww_clara','ww_silas']=60
        boundary(t,4)
        event=d.advance(t,w)
        self.assertEqual(event.kind,'mediated')
        self.assertEqual(event.helper,'ww_clara')
        self.assertIsNone(d.rivalry)
        self.assertGreater(w.relationship('ww_silas','ww_buck'),6)

    def test_ally_defends_target(self):
        t=table(); w=SaloonSocial(); d=SaloonDrama(FixedRng(.0))
        hostile(w); boundary(t,3); event=d.advance(t,w)
        self.assertEqual(event.source,'ww_silas')
        self.assertEqual(event.target,'ww_buck')
        w.relationships['ww_elias','ww_buck']=80
        boundary(t,4)
        event=d.advance(t,w)
        self.assertEqual(event.kind,'defended')
        self.assertEqual(event.helper,'ww_elias')
        self.assertLess(w.relationship('ww_elias','ww_silas'),50)
        self.assertGreater(w.relationship('ww_buck','ww_elias'),50)

    def test_neutral_resolution_preserves_player_and_pot(self):
        t=table(); w=SaloonSocial(); d=SaloonDrama(FixedRng(.99,.0))
        boundary(t,6)
        d.pending=DramaEvent('standoff','ww_silas','ww_buck')
        w.relationships['ww_clara','ww_buck']=90
        before=t.engine.player_stack,t.engine.pot,sum(t.engine.seat_stacks())
        player=t.controller.social.participants['player']
        result=d.resolve(t,w,'neutral')
        self.assertEqual(result.kind,'gunfight')
        self.assertEqual(result.eliminated,'ww_buck')
        self.assertTrue(t.engine.npc_busted[0])
        self.assertFalse(t.controller.social.participants['ww_buck'].alive)
        self.assertEqual(t.engine.player_stack,before[0])
        self.assertEqual(t.engine.pot,before[1])
        self.assertEqual(sum(t.engine.seat_stacks())+d.removed_chips,before[2])
        self.assertEqual((player.trust,player.mistakes),(50,0))
        self.assertLess(w.relationship('ww_clara','ww_silas'),50)
        self.assertEqual(t.controller.social.participants['ww_clara'].distrust,{})
        self.assertIsNone(d.resolve(t,w,'neutral'))
        self.assertEqual(d.cooldown_until,6+CONFLICT_COOLDOWN)

    def test_calm_resolution_and_reputation(self):
        t=table(); w=SaloonSocial(); d=SaloonDrama(FixedRng(.0))
        boundary(t,6); hostile(w)
        d.pending=DramaEvent('standoff','ww_silas','ww_buck')
        e=d.resolve(t,w,'calm')
        self.assertEqual(e.kind,'stand_down')
        self.assertEqual(len(d.survivors(t)),4)
        self.assertGreater(w.relationship('ww_silas','ww_buck'),10)
        self.assertEqual(t.controller.journal.count('ww_silas','mediated'),1)

    def test_support_has_social_tradeoff(self):
        t=table(); w=SaloonSocial(); d=SaloonDrama(FixedRng(.0))
        boundary(t,6); d.pending=DramaEvent('standoff','ww_silas','ww_buck')
        d.resolve(t,w,'support_source')
        s=t.controller.social.participants
        self.assertLess(s['ww_silas'].distrust['player'],50)
        self.assertGreater(s['ww_buck'].distrust['player'],50)

    def test_resolution_blocked_during_deal(self):
        t=table(); w=SaloonSocial(); d=SaloonDrama(FixedRng(.99))
        t.engine.start_hand()
        d.pending=DramaEvent('standoff','ww_buck','ww_clara')
        self.assertIsNone(d.resolve(t,w,'neutral'))
        self.assertEqual(len(d.survivors(t)),4)
        self.assertIsNotNone(d.pending)

    def test_busted_arc_discarded(self):
        t=table(); w=SaloonSocial(); d=SaloonDrama(FixedRng(.99))
        hostile(w); boundary(t,3); d.advance(t,w)
        t.engine.npc_busted[0]=True
        boundary(t,4)
        d.advance(t,w)
        self.assertIsNone(d.rivalry)
        self.assertIsNone(d.pending)

    def test_real_poker_hand_can_continue_after_npc_elimination(self):
        t=table(); g=t.engine; w=SaloonSocial(); d=SaloonDrama(FixedRng(.99,.0))
        g.dealing_style='automatic'
        self.assertTrue(g.start_hand())
        # Controlled real-engine check/call round; no synthetic settlement.
        for _ in range(8):
            for _ in range(20):
                if g.hand_complete or g.is_betting_round_complete(): break
                seat=g.current_actor
                if seat==0:
                    self.assertTrue(g.player_call() if g.get_player_amount_to_call() else g.player_check())
                elif seat>0:
                    n=seat-1
                    self.assertTrue(g.npc_call(n) if g.get_npc_amount_to_call(n) else g.npc_check(n))
                    g.advance_to_next_actor()
                else:
                    self.fail('Unexpected missing actor')
            if g.hand_complete: break
            self.assertTrue(g.advance_after_betting_round())
        self.assertTrue(g.hand_complete)
        pot=g.pot
        d.pending=DramaEvent('standoff','ww_silas','ww_buck')
        result=d.resolve(t,w,'neutral')
        self.assertEqual(result.kind,'gunfight')
        self.assertEqual(g.pot,pot)
        self.assertTrue(g.start_hand())
        self.assertNotIn(1,g.hand_seat_indexes)
        self.assertEqual(g.npc_hands[0],[])
        self.assertEqual(sum(g.seat_stacks())+g.pot+d.removed_chips,12500)

    def test_seeded_social_sequences_are_repeatable(self):
        def sim(seed):
            t=table(); w=SaloonSocial(); d=SaloonDrama(random.Random(seed))
            events=[]
            for hand in range(1,31):
                boundary(t,hand)
                w.on_new_hand(t)
                e=d.advance(t,w)
                if e:
                    events.append(e.kind)
                if d.pending:
                    events.append(d.resolve(t,w,'neutral').kind)
                if len(d.survivors(t))<2: break
            return events
        self.assertEqual(sim(8),sim(8))
        self.assertIn('argument',sim(8))


class SurfaceTest(unittest.TestCase):
    def test_standoff_hitboxes_and_draw(self):
        try:
            import pygame
        except ImportError:
            self.skipTest('pygame not installed')
        pygame.font.init()
        from solitaireplus.games.poker.wild_west_dynamics_ui import CHOICE_RECTS, PANEL, choice_at, draw_standoff
        canvas=pygame.Surface((1366,768))
        for key,rect in CHOICE_RECTS.items():
            self.assertTrue(PANEL.contains(rect))
            self.assertEqual(choice_at(rect.center),key)
        self.assertIsNone(choice_at((0,0)))
        draw_standoff(canvas,None,'Buck Hollister','Silas Boone',8)


if __name__=='__main__':
    unittest.main()
