"""Saloon presentation/pacing: pure regressions plus optional real surfaces."""
from pathlib import Path
import json
import random
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from solitaireplus.games.poker.wild_west_feed import DialogueFeed, ScrollFeed, AmbientCadence, message_delay
from solitaireplus.games.poker.wild_west_inspection import trait_adjectives, age_reaction_speed, live_relations, fate_color
from solitaireplus.games.poker.wild_west_165_rules import eliminate_gunned_npc
from solitaireplus.games.poker.wild_west_social import SaloonSocial
from solitaireplus.games.poker.wild_west_166_shootout import Shootout
from solitaireplus.games.poker.wild_west_text_books import read_section
from test_wild_west_16_16 import fixture

class FeedTests(unittest.TestCase):
    def test_fifo_and_reading_delay(self):
        feed=DialogueFeed(); displayed=[]
        publish=lambda s,m:displayed.append((s,m))
        for speaker,message in [('You','TEST player'),('A','TEST reply A'),('B','TEST reply B')]:
            feed.post(speaker,message,100,publish)
        self.assertEqual(displayed,[('You','TEST player')])
        self.assertTrue(feed.busy)
        self.assertFalse(feed.pump(100+message_delay('TEST player')-1,publish))
        self.assertTrue(feed.pump(100+message_delay('TEST player'),publish))
        self.assertEqual(displayed[-1][0],'A')
        self.assertTrue(feed.pump(100000,publish))
        self.assertEqual([s for s,_ in displayed],['You','A','B'])
        self.assertFalse(feed.busy)
    def test_urgent_and_no_catchup_burst(self):
        f=DialogueFeed(); shown=[]; emit=lambda s,m:shown.append(m)
        f.post('A','first',0,emit)
        f.post('B','second',0,emit)
        f.post('C','third',0,emit)
        f.post('Saloon','urgent',1,emit,urgent=True)
        self.assertEqual(shown,['first','urgent'])
        f.pump(100000,emit); f.pump(100000,emit)
        self.assertEqual(shown,['first','urgent','second'])
        self.assertEqual(len(f.pending),1)
        self.assertGreater(message_delay('X'*150),message_delay('X'))
    def test_scroll_keeps_view_on_append_and_cap(self):
        f=ScrollFeed(); wrap=lambda s:s.split('|')
        f.update(['a|b','c','d','e'],wrap,2)
        f.wheel(2,2)
        self.assertEqual(f.visible(2),['b','c'])
        f.update(['a|b','c','d','e','f|g'],wrap,2)
        self.assertEqual(f.visible(2),['b','c'])
        # When the first message ages out, anchor as far back as still exists.
        f.update(['c','d','e','f|g','h'],wrap,2)
        self.assertEqual(f.visible(2),['c','d'])
        f.wheel(-99,2)
        self.assertEqual(f.visible(2),['g','h'])
        f.update(['c','d','e','f|g','h','i'],wrap,2)
        self.assertEqual(f.visible(2),['h','i'])
    def test_cadence_uses_hand_time_and_idle_gate(self):
        c=AmbientCadence(random.Random(5))
        self.assertFalse(c.ready(1,0,busy=True))
        self.assertFalse(c.ready(1,0,active=False))
        self.assertTrue(c.ready(1,0))
        self.assertFalse(c.ready(1,99999))
        self.assertGreaterEqual(c.next_at,12000)
        self.assertLessEqual(c.next_at,24000)
        self.assertIn(c.next_hand,(2,3,4))
        self.assertFalse(c.ready(c.next_hand,c.next_at-1))
        self.assertTrue(c.ready(c.next_hand,c.next_at))

class InspectionTests(unittest.TestCase):
    def test_traits_extremes_middle_and_direction(self):
        self.assertEqual(trait_adjectives(dict(suspicion=1.9,forgiveness=.2,sociability=.9)),['Suspicious','Vengeful','Ambivert'])
        self.assertIn('Merciful',trait_adjectives({'forgiveness':2}))
        self.assertIn('Fearless',trait_adjectives({'courage':2}))
        self.assertIn('Disciplined',trait_adjectives({'impulsiveness':0}))
        self.assertEqual(len(trait_adjectives({})),3)
    def test_age_speed_and_real_duel_deadline(self):
        t,_,_=fixture(); c=t.controller; i=c.npc_ids[0]
        row=t.engine.npcs[0]; row['age']=25
        profile=c.effective_confrontation_profile(i)
        row['age']=65
        older=c.effective_confrontation_profile(i)
        self.assertLess(older.reaction,profile.reaction)
        self.assertEqual(profile.aim_window,older.aim_window)
        self.assertEqual(age_reaction_speed(25),1)
        self.assertEqual(age_reaction_speed(30),1)
        self.assertLess(age_reaction_speed(18),1)
        self.assertEqual(age_reaction_speed(100),.70)
        common=dict(target_indices=[0],names={0:'A'},aggressor='player',started_ms=0,player_level=1,trust=50,tension=50,notoriety=0,ammo=6,unprovoked=False)
        self.assertGreater(Shootout(**common,profiles={0:older}).target_time_limit_ms(0),
                           Shootout(**common,profiles={0:profile}).target_time_limit_ms(0))
    def test_live_relationships_and_fates(self):
        t,_,_=fixture(); a,b,c,d=t.controller.npc_ids
        world=SaloonSocial()
        world.relationships.update({(a,b):80,(a,c):15,(a,d):40})
        self.assertEqual(live_relations(t,world,a),[(c,15),(d,40),(b,80)])
        eliminate_gunned_npc(t,2,killer=a)
        eliminate_gunned_npc(t,3,cause='departed')
        self.assertEqual(live_relations(t,world,a),[(b,80)])
        self.assertEqual(t.engine.wild_west_fates[c],{'cause':'gunned','killer':a})
        self.assertEqual(fate_color(t.engine.wild_west_fates[c]),(225,55,55))
        self.assertEqual(fate_color(t.engine.wild_west_fates[d]),(245,245,245))

class ContextTests(unittest.TestCase):
    def test_greeting_only_opening_unless_explicit_later(self):
        t,_,_=fixture(); a,b,*_=t.controller.npc_ids
        t.engine.npcs[0]['social_type']='chatty'
        row=(a,b,['TEST HELLO'],'greet','*',{})
        with patch('solitaireplus.games.poker.wild_west_social.LINES',(row,)),patch('solitaireplus.games.poker.wild_west_social.load_dialogue',return_value={}):
            t.engine.hand_number=1
            self.assertEqual(SaloonSocial().on_new_hand(t),'TEST HELLO')
            t.engine.hand_number=25
            self.assertNotEqual(SaloonSocial().on_new_hand(t),'TEST HELLO')
        with patch('solitaireplus.games.poker.wild_west_social.LINES',(row[:5]+({'phase':'later'},),)),patch('solitaireplus.games.poker.wild_west_social.load_dialogue',return_value={}):
            self.assertEqual(SaloonSocial().on_new_hand(t),'TEST HELLO')
    def test_recovery_seed_contains_opening_context(self):
        root=Path(__file__).resolve().parents[3]
        seed=json.loads((root/'data/wild_west_dialogue_recovery.json').read_text(encoding='utf-8'))
        # A later authoring edit is legitimate, so compare schema/required sections,
        # not exact current prose. Installation verifies exact source separately.
        self.assertIn('npc_conversations.json',seed)
        self.assertTrue(any(row.get('phase')=='opening' for row in seed['npc_conversations.json']))
        self.assertTrue(read_section(root/'solitaireplus/games/poker/wild_west_dialogue','npc_conversations.json'))

try:
    import pygame
except ImportError:
    pygame=None

@unittest.skipIf(pygame is None,'pygame-ce not installed')
class SurfaceTests(unittest.TestCase):
    def test_feed_hittests_and_clip(self):
        from solitaireplus.games.poker import wild_west_presentation as p
        pygame.font.init()
        font=pygame.font.Font(None,22)
        run=SimpleNamespace(chat_feed=ScrollFeed(),log_feed=ScrollFeed(),dialogue_feed=DialogueFeed(),chat_open=False)
        surface=pygame.Surface((1366,768))
        before=surface.get_clip()
        with patch.object(p,'get_holdem_fonts',return_value={'small':font,'tiny':font}),patch.object(p.state,'holdem_active_tab','chat'):
            p.draw_wild_west_feed(surface,p.WW_FEED_TABS['chat'].center,run,[],['TEST '*20]*30,locked=True)
            p.scroll_wild_west_feed(run,[],['TEST '*20]*30,3)
            self.assertGreater(run.chat_feed.scroll,0)
        self.assertEqual(surface.get_clip(),before)
        self.assertEqual(p.WW_FEED_RECT.right,p.WW_AMMO_RECT.right)
        self.assertEqual(p.get_feed_tab_at(p.WW_FEED_TABS['quick'].center),'quick')
    def test_hover_living_and_eliminated(self):
        from solitaireplus.games.poker import wild_west_presentation as p
        pygame.font.init()
        t,rep,_=fixture()
        surface=pygame.Surface((1366,768))
        font=pygame.font.Font(None,22)
        with patch.object(p,'get_holdem_fonts',return_value={'tiny':font,'small':font}),patch.object(p,'draw_translucent_panel',wraps=p.draw_translucent_panel) as panels:
            p.draw_hover_distrust(surface,t,SaloonSocial(),p.PORTRAIT_RECTS[0].center,reputation=rep)
            box=panels.call_args.args[1]
            self.assertTrue(surface.get_rect().contains(box))
            eliminate_gunned_npc(t,0,killer=t.controller.player_id)
            p.draw_hover_distrust(surface,t,SaloonSocial(),p.PORTRAIT_RECTS[0].center,reputation=rep)
            self.assertLess(panels.call_args.args[1].height,box.height)

if __name__=='__main__': unittest.main()
