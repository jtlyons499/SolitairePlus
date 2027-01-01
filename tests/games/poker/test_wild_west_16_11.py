"""Character-specific arcade confrontations and the warning lifecycle."""
import json
import tempfile
import unittest
from pathlib import Path

from solitaireplus.games.poker.wild_west_confrontations import (
    ChallengeHistory, ConfrontationProfile, DEFAULT_PROFILES, effective_profile, load_profiles, validate_profiles,
)
from solitaireplus.games.poker.wild_west_166_rules import GunfightReputation
from solitaireplus.games.poker.wild_west_166_shootout import Shootout
from solitaireplus.games.poker.wild_west_engine import create_wild_west_table
from solitaireplus.games.poker.wild_west_roster import DEFAULT_CONFIG, select_roster


def table():
    rows=select_roster(DEFAULT_CONFIG)
    t=create_wild_west_table(rows,starting_stack=2500,npc_ids=[row['id'] for row in rows])
    assert t.engine.start_hand()
    return t


class ProfileTests(unittest.TestCase):
    def test_defaults_and_custom_ids(self):
        self.assertEqual(len(set(DEFAULT_PROFILES.values())),4)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'profiles.json'
            path.write_text(json.dumps({'custom':{'reaction':1.15},'ww_buck':{'restraint':.8}}))
            profiles=load_profiles(path)
            self.assertEqual(profiles['custom'],ConfrontationProfile(reaction=1.15))
            self.assertEqual(profiles['ww_buck'].restraint,.8)
            self.assertEqual(profiles['ww_buck'].aim_window,DEFAULT_PROFILES['ww_buck'].aim_window)
            self.assertEqual(profiles['ww_clara'],DEFAULT_PROFILES['ww_clara'])
            path.write_text('{invalid')
            self.assertEqual(load_profiles(path),DEFAULT_PROFILES)

    def test_reject_bad_fields_and_nonfinite_values(self):
        for row in ({'reaction':float('nan')},{'reaction':True},{'aim_window':2},{'restraint':-1},{'x':1},[]):
            with self.subTest(row=row),self.assertRaises(ValueError):
                validate_profiles({'custom':row})

    def test_mood_snapshots_are_bounded_and_do_not_mutate_defaults(self):
        base=DEFAULT_PROFILES['ww_silas']
        fear=effective_profile(base,'intimidated')
        confidence=effective_profile(base,'confident')
        self.assertLess(fear.reaction,base.reaction)
        self.assertGreater(fear.aim_window,base.aim_window)
        self.assertLessEqual(confidence.reaction,1.25)
        self.assertEqual(base,DEFAULT_PROFILES['ww_silas'])
        t=table()
        self.assertEqual(t.controller.confrontation_profile('unknown'),ConfrontationProfile())


class ShootoutTests(unittest.TestCase):
    def shootout(self):
        return Shootout([0,1],{0:'A',1:'B'},'player',1000,1,50,60,0,6,True,
                         profiles={0:ConfrontationProfile(1.25,.75),
                                   1:ConfrontationProfile(.8,1.25)})

    def test_individual_windows_and_clocks(self):
        d=self.shootout()
        self.assertLess(d.hit_radius(0),d.hit_radius(1))
        self.assertLess(d.target_time_limit_ms(0),d.target_time_limit_ms(1))
        self.assertEqual(d.time_limit_ms(),d.target_time_limit_ms(0))
        center=d.target_positions()[0]
        hit=next(ms for ms in range(1000,2000) if abs(d.crosshair_x(ms)-center)<=d.hit_radius(0)//2)
        self.assertEqual(d.fire(hit).target_index,0)
        self.assertEqual(d.time_limit_ms(),d.target_time_limit_ms(1))
        self.assertFalse(d.timed_out(1000+d.target_time_limit_ms(0)))
        self.assertTrue(d.timed_out(1000+d.target_time_limit_ms(1)))

    def test_narrow_window_is_enforced(self):
        d=self.shootout()
        center=d.target_positions()[0]
        at=next(ms for ms in range(1000,2000)
                if d.hit_radius(0)<abs(d.crosshair_x(ms)-center)<=d.hit_radius(1))
        self.assertEqual(d.fire(at).outcome,'miss')
        self.assertEqual(d.ammo,5)

    def test_fastest_remaining_target_enforces_timeout(self):
        d=self.shootout()
        self.assertEqual(d.fire(1000+d.target_time_limit_ms(0)).outcome,'miss')
        self.assertEqual(d.ammo,6)
        self.assertFalse(d.hit)


class ChallengeTests(unittest.TestCase):
    def setUp(self):
        self.t=table()
        self.rep=GunfightReputation()
        self.rep.initialize(self.t)
        self.state=ChallengeHistory()

    def test_restraint_affects_duration_and_receptivity(self):
        a=ChallengeHistory().open(self.t,self.rep,1,1000)
        b=ChallengeHistory().open(self.t,self.rep,2,1000)
        self.assertGreater(a.duration_ms,b.duration_ms)
        self.assertTrue(a.can_appease)
        self.assertFalse(b.can_appease)

    def test_warning_is_once_per_hand_and_does_not_touch_chips(self):
        g=self.t.engine
        before=(g.player_stack,tuple(g.npc_stacks),g.pot)
        warning=self.state.open(self.t,self.rep,1,1000)
        self.assertIsNotNone(warning)
        self.assertIsNone(self.state.open(self.t,self.rep,2,1001))
        self.assertEqual(self.state.resolve('apologize',1001),'calmed')
        self.assertIsNone(self.state.resolve('face',1002))
        self.assertIsNone(self.state.open(self.t,self.rep,2,1003))
        self.assertEqual(before,(g.player_stack,tuple(g.npc_stacks),g.pot))
        self.assertFalse(g.career_session_rated)

    def test_timeout_and_rejected_apology(self):
        challenge=self.state.open(self.t,self.rep,1,1000)
        self.assertFalse(challenge.timed_out(1000+challenge.duration_ms-1))
        self.assertEqual(self.state.resolve('apologize',1000+challenge.duration_ms),'duel')
        self.assertEqual(self.state.appeased,{})
        self.t.engine.hand_number+=1
        challenge=self.state.open(self.t,self.rep,2,1000)
        self.assertFalse(challenge.can_appease)
        self.assertEqual(self.state.resolve('apologize',1001),'duel')

    def test_cannot_warn_during_deal_or_after_settlement(self):
        self.t.engine.hand_complete=True
        self.assertIsNone(self.state.open(self.t,self.rep,1,1000))
        self.t.engine.hand_complete=False
        self.t.engine.deal=object()
        self.assertIsNone(self.state.open(self.t,self.rep,1,1000))
        self.t.engine.deal=None
        self.t.engine.npc_busted[1]=True
        self.assertIsNone(self.state.open(self.t,self.rep,1,1000))


if __name__=='__main__':
    unittest.main()
