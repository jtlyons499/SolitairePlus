"""Reputation and consequences: deterministic, isolated from career state."""
import unittest
from solitaireplus.games.poker.wild_west_saloon import speak, influence, buy_round
from solitaireplus.games.poker.wild_west_social import SaloonSocial
from solitaireplus.games.poker.wild_west_165_rules import should_npc_draw
from solitaireplus.games.poker.wild_west_166_rules import GunfightReputation
from solitaireplus.games.poker.wild_west_dealing import DealerSocial
from solitaireplus.games.poker.wild_west_engine import create_wild_west_table
from solitaireplus.games.poker.wild_west_roster import DEFAULT_CONFIG, select_roster


def table():
    rows = select_roster(DEFAULT_CONFIG)
    return create_wild_west_table(rows, starting_stack=2500, npc_ids=[r['id'] for r in rows])


class ReputationTests(unittest.TestCase):
    def setUp(self):
        self.t = table()
        self.g = self.t.engine
        self.p = self.t.controller.psychology
        self.w = SaloonSocial()
        self.a = self.t.controller.npc_ids[0]
        self.b = self.t.controller.npc_ids[1]
        self.g.start_hand()
        self.p.begin_hand(self.t)

    def test_truce_and_break(self):
        speak(self.t, 'truce', self.a)
        m = self.p.state(self.a)
        self.assertTrue(m.truce)
        person = self.t.controller.social.participants[self.a]
        person.adjust_distrust('player',100)
        self.t.controller.social.adjust_tension(100)
        self.t.controller.social.participants['player'].adjust_mistakes(100)
        self.assertFalse(should_npc_draw(self.t,self.a,2,0,100))
        speak(self.t,'stare',self.a)
        self.assertFalse(m.truce)
        self.assertGreaterEqual(m.grudge,30)
        self.assertTrue(should_npc_draw(self.t,self.a,2,0,100))

    def test_refusal_free_and_round_charges_only_acceptances(self):
        m = self.p.state(self.a)
        m.grudge=65
        self.t.controller.social.participants[self.a].adjust_distrust('player',100)
        before = self.g.player_stack
        r=speak(self.t,'whiskey',self.a)
        self.assertFalse(r.accepted)
        self.assertEqual(before,self.g.player_stack)
        results=buy_round(self.t)
        self.assertEqual(sum(r.accepted for r in results),3)
        self.assertEqual(before-self.g.player_stack,15)
        prior=m.grudge
        speak(self.t,'apologize',self.a)
        self.assertLess(m.grudge,prior)

    def test_contradiction_stays_in_memory(self):
        influence(self.t,self.w,'defend',self.a,self.b)
        m=self.p.state(self.a)
        self.assertIn(self.b,m.supported)
        speak(self.t,'truce',self.a)
        influence(self.t,self.w,'rumor',self.a,self.b)
        self.assertFalse(m.truce)
        self.assertGreaterEqual(m.grudge,45)
        before=m.grudge
        self.g.hand_number+=1
        self.p.begin_hand(self.t)
        self.assertEqual(m.grudge,before)
        self.assertLess(m.goodwill,24)

    def test_poker_net_uses_preblind_baseline_and_deduplicates(self):
        i=self.t.controller.npc_ids.index(self.a)
        m=self.p.state(self.a)
        self.assertEqual(self.p.starting[self.a],2500)
        self.g.npc_stacks[i]=1800
        self.g.hand_complete=True
        self.g.winner_indexes=[2]
        self.w._change(self.a,self.b,-30)
        self.p.settle(self.t,self.w)
        self.assertEqual(m.loss_streak,1)
        prior=m.frustration
        self.assertGreater(prior,10)
        self.p.settle(self.t,self.w)
        self.assertEqual(prior,m.frustration)
        m.frustration=80
        self.g.npcs[i]['impulsiveness']=1.5
        self.assertEqual(self.p.personality(self.t,self.a,'balanced'),'aggressive')
        m.fear=80
        self.assertEqual(self.p.personality(self.t,self.a,'balanced'),'timid')

    def test_only_current_public_showdown_can_expose_boast(self):
        m=self.p.state(self.a)
        speak(self.t,'big_hand',self.a)
        self.g.hand_complete=True
        self.g.hand_history.add('showdown_hand','test',hand_number=self.g.hand_number-1,
                                actor_index=0,hand_name='High Card')
        self.p.settle(self.t,self.w)
        self.assertEqual(m.exposed_claims,0)
        self.g.hand_number+=1
        self.p.begin_hand(self.t)
        speak(self.t,'big_hand',self.a)
        self.g.hand_history.add('showdown_hand','test',hand_number=self.g.hand_number,
                                actor_index=0,hand_name='High Card')
        self.p.settle(self.t,self.w)
        self.assertEqual(m.exposed_claims,1)

    def test_actual_cheating_breaks_truce(self):
        speak(self.t,'truce',self.a)
        d=DealerSocial()
        r=GunfightReputation()
        d.penalize(self.t,r,1,cheating=False)
        self.assertTrue(self.p.state(self.a).truce)
        d.penalize(self.t,r,1,cheating=True)
        self.assertFalse(self.p.state(self.a).truce)
        self.assertGreaterEqual(self.p.state(self.a).grudge,50)

    def test_friend_elimination_has_witness_consequence(self):
        self.w._change(self.a,self.b,30)
        speak(self.t,'truce',self.a)
        self.p.witness_elimination(self.t,self.w,self.b,'player')
        m=self.p.state(self.a)
        self.assertFalse(m.truce)
        self.assertGreaterEqual(m.grudge,60)

    def test_context_priority_and_authored_fallback(self):
        self.p.lines={'*|joke|*|*|*':'[JOKE - PLACEHOLDER]'}
        self.assertEqual(self.p.reply(self.t,self.a,'joke','existing'),'existing')
        self.p.lines.update({'*|joke|calm|*|*':'TEST GENERAL',
                             f'{self.a}|joke|calm|*|*':'TEST SPECIFIC'})
        self.assertEqual(self.p.reply(self.t,self.a,'joke','existing'),'TEST SPECIFIC')

    def test_departure_after_settlement_only(self):
        m=self.p.state(self.a)
        m.frustration=95
        m.fear=50
        m.loss_streak=5
        self.g.npcs[0]['courage']=.5
        stack=self.g.npc_stacks[0]
        self.assertIsNone(self.p.maybe_depart(self.t))
        self.g.hand_complete=True
        pot=self.g.pot
        self.assertEqual(self.p.maybe_depart(self.t),self.a)
        self.assertEqual(stack,self.p.departed_chips)
        self.assertEqual(pot,self.g.pot)
        self.assertTrue(self.g.npc_busted[0])
        self.assertIsNone(self.p.maybe_depart(self.t))
        self.assertEqual(table().controller.psychology.state(self.a).grudge,0)


if __name__ == '__main__':
    unittest.main()
