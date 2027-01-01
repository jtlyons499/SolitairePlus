"""Regression coverage for 16.8.1 social, dealer input, and roster selection."""
import unittest
from copy import deepcopy
from types import SimpleNamespace

from solitaireplus.games.poker.wild_west_roster import DEFAULT_CONFIG, RosterSelection, select_roster
from solitaireplus.games.poker.wild_west_engine import create_wild_west_table
from solitaireplus.games.poker.wild_west_dealing_engine import WildWestDealingGame
from solitaireplus.games.poker.wild_west_dealing import trick_enabled, hint_destination, DealerSocial
from solitaireplus.games.poker.wild_west_saloon import speak, influence, action_available, buy_round
from solitaireplus.games.poker.wild_west_social import SaloonSocial
from solitaireplus.games.poker.wild_west_journal import SaloonJournal, fresh_targets, relationship_label
from solitaireplus.games.poker.wild_west_166_rules import GunfightReputation


def table():
    rows=select_roster(DEFAULT_CONFIG)
    return create_wild_west_table(rows,starting_stack=2500,
                                  npc_ids=[r['id'] for r in rows],
                                  engine_factory=WildWestDealingGame)


class RulesTests(unittest.TestCase):
    def test_whiskey_goodwill_diminishes_and_is_session_local(self):
        t=table()
        t.controller.drinking.state('ww_buck').taste=60  # Force all three offers accepted.
        effects=[abs(speak(t,'whiskey','ww_buck').distrust_delta) for _ in range(3)]
        self.assertGreater(effects[0],effects[1])
        self.assertGreaterEqual(effects[1],effects[2])
        self.assertEqual(t.engine.player_stack,2485)
        self.assertEqual(t.controller.journal.count('ww_buck','whiskey'),3)
        self.assertEqual(table().controller.journal.count('ww_buck','whiskey'),0)

    def test_recorded_threat_and_apology(self):
        t=table()
        speak(t,'stare','ww_buck')
        self.assertEqual(t.controller.journal.count('ww_buck','threats'),1)
        result=speak(t,'apologize','ww_buck')
        self.assertLess(result.distrust_delta,0)
        self.assertEqual(t.controller.journal.count('ww_buck','apologize'),1)

    def test_truce_can_be_declined(self):
        t=table(); person=t.controller.social.participants['ww_buck']
        person.adjust_distrust('player',45)
        result=speak(t,'truce','ww_buck')
        self.assertEqual(result.distrust_delta,0)
        self.assertIn('declined',result.status)

    def test_mocking_friendly_outlaw_backfires(self):
        t=table(); w=SaloonSocial()
        w.relationships['ww_buck','ww_clara']=80
        _,_,delta=influence(t,w,'mock','ww_buck','ww_clara')
        self.assertEqual(delta,0)
        self.assertEqual(w.relationship('ww_buck','ww_clara'),80)
        self.assertGreater(t.controller.social.participants['ww_buck'].distrust['player'],50)
        self.assertIn('backfired',t.controller.journal.entries[-1].detail)

    def test_praise_records_support_and_relationship(self):
        t=table(); w=SaloonSocial()
        _,_,delta=influence(t,w,'praise','ww_buck','ww_clara')
        self.assertGreater(delta,0)
        self.assertEqual(t.controller.journal.count('ww_clara','supported'),1)
        self.assertEqual(t.controller.journal.entries[-1].kind,'relationship')

    def test_take_side_has_two_effects(self):
        t=table(); w=SaloonSocial()
        _,_,delta=influence(t,w,'take_side','ww_buck','ww_clara')
        self.assertLess(delta,0)
        self.assertLess(t.controller.social.participants['ww_buck'].distrust['player'],50)

    def test_clamped_delta_is_actual(self):
        t=table(); w=SaloonSocial()
        w.relationships['ww_buck','ww_clara']=100
        _,_,delta=influence(t,w,'praise','ww_buck','ww_clara')
        self.assertEqual(delta,0)

    def test_disabled_activities(self):
        t=table(); t.engine.start_hand()
        rep=GunfightReputation()
        self.assertFalse(action_available(t,'reload',0,1,True,rep))
        self.assertFalse(action_available(t,'rumor',0,0,True,rep))
        self.assertFalse(action_available(t,'whiskey',0,1,False,rep))
        t.engine.npc_busted[0]=True
        self.assertFalse(action_available(t,'rumor',0,1,True,rep))
        self.assertFalse(action_available(t,'rumor',1,0,True,rep))
        self.assertTrue(action_available(t,'buy_round',-1,-1,True,rep))
        with self.assertRaises(ValueError): speak(t,'whiskey','ww_buck')
        t.engine.player_stack=15
        self.assertFalse(action_available(t,'buy_round',1,2,True,rep))
        with self.assertRaises(ValueError): buy_round(t)

    def test_roster_selection_paging_model_and_config_unchanged(self):
        config=deepcopy(DEFAULT_CONFIG)
        for i in range(9):
            config['npcs'].append(dict(config['npcs'][0],id=f'ww_test{i}'))
        expected=deepcopy(config)
        picker=RosterSelection(config,config['custom_ids'])
        picker.choose_mode('custom')
        self.assertEqual(picker.selected,[])
        self.assertFalse(picker.ready)
        for identity in config['custom_ids']:
            picker.toggle(identity)
        picker.toggle('ww_test8')  # no fifth seat
        self.assertEqual(len(picker.selected),4)
        picker.toggle('ww_buck')
        self.assertFalse(picker.ready)
        with self.assertRaises(ValueError): picker.result()
        picker.toggle('ww_test8')
        self.assertTrue(picker.ready)
        self.assertIn('ww_test8',[r['id'] for r in select_roster(picker.result())])
        self.assertEqual(config,expected)

    def test_relationship_labels(self):
        self.assertEqual([relationship_label(n) for n in (0,15,16,35,36,64,65,84,85,100)],
                         ['Hostile','Hostile','Distrustful','Distrustful','Neutral','Neutral','Friendly','Friendly','Loyal','Loyal'])

    def test_selection_repair(self):
        self.assertEqual(fresh_targets([True,False,True,False],0,1),(1,3))
        self.assertEqual(fresh_targets([False,True,True,True]),(0,-1))
        self.assertEqual(fresh_targets([True]*4),(-1,-1))

    def test_journal_retains_full_order_and_cheating_memory(self):
        t=table(); journal=t.controller.journal
        for i in range(203):
            journal.record(i,'social',str(i))
        self.assertEqual(len(journal.entries),203)
        self.assertEqual(journal.entries[0].hand,0)
        dealer=DealerSocial(journal=journal)
        dealer.log(204,'caught_peek',1)
        self.assertEqual(journal.entries[-1].detail,'caught_peek')
        dealer.penalize(t,GunfightReputation(),1,cheating=True)
        self.assertEqual(journal.count('ww_buck','caught_cheating'),1)
        self.assertEqual(SaloonJournal().entries,[])

    def test_realistic_never_reveals_target_and_tricks_match_state(self):
        t=table(); t.engine.start_hand(); deal=t.engine.deal
        self.assertIsNone(hint_destination(deal,'realistic',True))
        self.assertIsNone(hint_destination(deal,'hybrid',False))
        self.assertEqual(hint_destination(deal,'hybrid',True),deal.expected)
        self.assertFalse(trick_enabled(deal,'expose'))
        self.assertTrue(trick_enabled(deal,'peek'))
        deal.cheat('peek')
        self.assertFalse(trick_enabled(deal,'peek'))
        deal.place(deal.expected)
        self.assertTrue(trick_enabled(deal,'expose'))
        deal.expose()
        self.assertFalse(trick_enabled(deal,'expose'))


class SurfaceTests(unittest.TestCase):
    def test_native_panels_and_hitboxes(self):
        try:
            import pygame
        except ImportError:
            self.skipTest('pygame not installed')
        pygame.font.init()
        from solitaireplus.games.poker.wild_west_presentation import (
            get_chat_at, draw_dialogue_menu, CHAT_TABS, DIRECT_RECTS, INFLUENCE_RECTS)
        from solitaireplus.games.poker.wild_west_dealing_ui import DealerPanel, LIVE_DECK, live_slots, LIVE_TRICKS
        from solitaireplus.games.poker.wild_west_roster_ui import roster_click, MODE_RECTS, ROWS, NEXT, APPLY
        t=table(); t.engine.start_hand()
        rep=GunfightReputation()
        surface=pygame.Surface((1366,768))
        for mode in ('direct','about','relationships','debug'):
            draw_dialogue_menu(surface,t,None,0,True,1,mode,SaloonSocial(),rep)
        # A button belonging to an invisible tab cannot fire its action.
        self.assertEqual(get_chat_at(DIRECT_RECTS['whiskey'].center,mode='direct'),('action','whiskey'))
        self.assertNotEqual(get_chat_at(DIRECT_RECTS['whiskey'].center,mode='about'),('action','whiskey'))
        self.assertEqual(get_chat_at(INFLUENCE_RECTS['rumor'].center,mode='about'),('action','rumor'))
        self.assertNotEqual(get_chat_at(INFLUENCE_RECTS['rumor'].center,mode='direct'),('action','rumor'))
        self.assertEqual(get_chat_at(CHAT_TABS['relationships'].center,mode='direct'),('tab','relationships'))
        p=DealerPanel(mode='')
        for rect in live_slots(t.engine.deal).values():
            self.assertFalse(rect.colliderect(LIVE_DECK))
        # Disabled expose click must not translate into any cheat.
        down=SimpleNamespace(type=pygame.MOUSEBUTTONDOWN,button=1)
        up=SimpleNamespace(type=pygame.MOUSEBUTTONUP,button=1)
        self.assertIsNone(p.action(down,LIVE_TRICKS['expose'].center,t.engine.deal,'realistic'))
        p.action(down,LIVE_DECK.center,t.engine.deal,'realistic')
        target=t.engine.deal.expected
        self.assertEqual(p.action(up,live_slots(t.engine.deal)[target].center,t.engine.deal,'realistic'),('place',target))
        p.draw_live(surface,None,t.engine,{}, {},None)
        config=deepcopy(DEFAULT_CONFIG)
        config['npcs'] += [dict(config['npcs'][0],id=f'new{i}') for i in range(5)]
        selection=RosterSelection(config,config['custom_ids'])
        roster_click(selection,MODE_RECTS['custom'].center)
        self.assertEqual(selection.selected, [])
        self.assertFalse(selection.ready)
        self.assertIsNone(roster_click(selection, APPLY.center))
        for rect in ROWS[:3]:
            roster_click(selection, rect.center)
        self.assertFalse(selection.ready)
        roster_click(selection,NEXT.center)
        self.assertEqual(selection.page, 1)
        roster_click(selection,ROWS[0].center)
        self.assertTrue(selection.ready)
        self.assertEqual(roster_click(selection, APPLY.center), "apply")
        roster_click(selection, ROWS[0].center)
        self.assertFalse(selection.ready)
        self.assertIsNone(roster_click(selection, APPLY.center))

if __name__=='__main__':
    unittest.main()
