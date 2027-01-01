"""16.18 delivery, balance, authoring, AI and optional graphical regressions."""
from pathlib import Path
import json
import random
import shutil
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from solitaireplus.games.poker.wild_west_actions import crossed_blunder_thresholds
from solitaireplus.games.poker.wild_west_feed import DialogueFeed, message_delay
from solitaireplus.games.poker.wild_west_drinking import (
    DrinkingSystem, DrinkingState, impairment, trait_willingness,
    large_error_probability, appraisal_noise, dealer_error_probability, chatter_key, drink_line)
from solitaireplus.games.poker.wild_west_saloon import speak,buy_round,possible_whiskey_count
from solitaireplus.games.poker.wild_west_roster import load_roster, RosterSelection
from solitaireplus.games.poker.wild_west_dialogue import _valid_section
from solitaireplus.games.poker.wild_west_text_books import read_section
from solitaireplus.games.poker.ai import decide_poker_action
from solitaireplus.games.poker.wild_west_dealing_engine import WildWestDealingGame
from tools.check_wild_west_dialogue import audit
from tools.simulate_wild_west_drinking import simulate
from test_wild_west_16_16 import fixture
from test_wild_west_16_8_1 import table

ROOT=Path(__file__).resolve().parents[3]
BOOKS=ROOT/'solitaireplus/games/poker/wild_west_dialogue'


class FeedTests(unittest.TestCase):
    def test_delay_bounds_and_interleaving(self):
        f=DialogueFeed(); shown=[]; emit=lambda s,m:shown.append((s,m))
        self.assertEqual(message_delay('x'),1125)
        self.assertEqual(message_delay('x'*300),4500)
        f.post('You','TEST question',0,emit,exchange=True)
        f.post('A','TEST response',0,emit,identity='a')
        f.post('Saloon','TEST urgent',1,emit,urgent=True)
        self.assertEqual([s for s,_ in shown],['You','Saloon'])
        self.assertFalse(f.pump(message_delay('TEST question')-1,emit))
        self.assertTrue(f.pump(message_delay('TEST question'),emit))
        self.assertEqual(shown[-1][0],'A')
    def test_bounded_urgent_spam_and_archive(self):
        f=DialogueFeed(); shown=[]; emit=lambda s,m:shown.append(m)
        f.post('You','TEST',0,emit,exchange=True)
        for i in range(100):
            f.post('A',str(i),1,emit,ambient=True,identity='a')
            f.post('Saloon','BLUNDER '+str(i),2,emit,urgent=True)
        self.assertEqual(len(f.pending),12)
        self.assertEqual(f.archived,88)
        self.assertEqual(len(shown),101)
        f.post('B','TEST reply',3,emit,identity='b')
        f.post('B','TEST reply',3,emit,identity='b')
        self.assertEqual(sum(x.identity=='b' for x in f.pending),1)
        f.archive(lambda line:line.identity=='a')
        self.assertEqual(len(f.pending),1)
        f.post('You','new',4,emit,exchange=True)
        self.assertFalse(f.pending)
        self.assertEqual(shown[-1],'new')
    def test_thresholds_recross(self):
        self.assertEqual(crossed_blunder_thresholds(74,100),(75,100))
        self.assertEqual(crossed_blunder_thresholds(100,100),())
        self.assertEqual(crossed_blunder_thresholds(100,75),())
        self.assertEqual(crossed_blunder_thresholds(75,100),(100,))
        self.assertEqual(crossed_blunder_thresholds(70,82),(75,))


class DrinkingTests(unittest.TestCase):
    def test_individual_decline_charge_and_cap(self):
        t,_,_=fixture(); c=t.controller; a,b,*_=c.npc_ids
        state=c.drinking.state(a); other=c.drinking.state(b)
        before=t.engine.player_stack
        state.taste=-60
        self.assertTrue(speak(t,'whiskey',a).accepted)
        self.assertTrue(speak(t,'whiskey',a).accepted)
        with patch.object(c.drinking.rng,'random',return_value=.99):
            result=speak(t,'whiskey',a)
        self.assertFalse(result.accepted)
        self.assertEqual((state.level,state.accepted,state.declined,other.level),(20,2,1,0))
        self.assertEqual(t.engine.player_stack,before-10)
        self.assertTrue(result.reply_line)
        for _ in range(8): state.accept()
        self.assertEqual(state.level,100)
        self.assertEqual(state.chance(),0)
        self.assertFalse(speak(t,'whiskey',a).accepted)
        self.assertEqual(t.engine.player_stack,before-10)
        self.assertTrue(c.drinking.settle(1)); self.assertEqual(state.level,98)
        self.assertFalse(c.drinking.settle(1)); self.assertEqual(state.level,98)
        self.assertEqual(fixture()[0].controller.drinking.state(a).level,0)
    def test_round_only_accepted_charged(self):
        t,_,_=fixture(); c=t.controller; ids=c.npc_ids
        for identity in ids:
            st=c.drinking.state(identity); st.accept(); st.accept()
        for identity in ids[:2]: c.drinking.state(identity).taste=60
        for identity in ids[2:]: c.drinking.state(identity).taste=-60
        before=t.engine.player_stack
        with patch.object(c.drinking.rng,'random',return_value=.5):
            results=buy_round(t)
        self.assertEqual([r.accepted for r in results],[True,True,False,False])
        self.assertEqual([c.drinking.state(i).level for i in ids],[30,30,20,20])
        self.assertEqual(t.engine.player_stack,before-10)
    def test_insufficient_round_no_side_effect_or_rng(self):
        t,_,_=fixture(); c=t.controller; t.engine.player_stack=10
        before=c.drinking.rng.getstate()
        self.assertEqual(possible_whiskey_count(t,c.npc_ids),4)
        self.assertEqual(c.drinking.rng.getstate(),before)
        with self.assertRaises(ValueError): buy_round(t)
        self.assertEqual(c.drinking.rng.getstate(),before)
        self.assertEqual(t.engine.player_stack,10)
        self.assertTrue(all(not s.accepted for s in c.drinking.states.values()))
    def test_hostile_refusal_and_diminishing_goodwill(self):
        t,_,_=fixture(); c=t.controller; identity=c.npc_ids[0]
        person=c.social.participants[identity]
        person.distrust[c.player_id]=90
        c.psychology.state(identity).grudge=60
        before=t.engine.player_stack
        self.assertFalse(speak(t,'whiskey',identity).accepted)
        self.assertEqual(t.engine.player_stack,before)
        self.assertEqual(c.drinking.state(identity).level,0)
        self.assertEqual(c.journal.count(identity,'whiskey'),0)
        person.distrust[c.player_id]=50
        c.psychology.state(identity).grudge=0
        c.drinking.state(identity).taste=60
        with patch.object(c.drinking.rng,'random',return_value=.1):
            for _ in range(12):
                speak(t,'whiskey',identity)
                c.drinking.settle(_+1)
        self.assertLess(c.psychology.state(identity).goodwill,25)
    def test_traits_and_distrust(self):
        for key in ('suspicion','courage'):
            self.assertLess(trait_willingness({key:2}),trait_willingness({key:0}),key)
        for key in ('impulsiveness','manipulability','sociability','aggression'):
            self.assertGreater(trait_willingness({key:2}),trait_willingness({key:0}),key)
        self.assertLess(trait_willingness({'dislikes_smoking':True}),trait_willingness({'dislikes_smoking':False}))
        state=DrinkingState(accepted=2,level=20)
        self.assertGreater(state.chance(20),state.chance(80))
        prior=state.chance(); state.accept()
        self.assertLess(state.chance(),prior)
    def test_seeded_roster_distribution(self):
        rows=load_roster(ROOT/'data/wild_west_npcs.json')['npcs']
        bands,_=simulate(rows,trials=150,seed=1618)
        total=sum(bands.values())
        self.assertEqual(total,len(rows)*150)
        # Calibration, not a forced quota. Wide confidence bounds for stochastic runs.
        self.assertTrue(.09<bands['60-79']/total<.22)
        self.assertTrue(.05<bands['80-100']/total<.16)
    def test_chatter_eligibility_and_rotation(self):
        t,_,_=fixture(); c=t.controller; a,b,*_=c.npc_ids
        state=c.drinking.state(a); state.level=65
        t.engine.npcs[0]['social_type']='quiet'
        with patch.object(c.drinking.chatter_rng,'random',return_value=0):
            self.assertEqual(c.drinking.ambient(t),(a,'heavy'))
            self.assertIsNone(c.drinking.ambient(t))
            t.engine.hand_number+=3
            self.assertEqual(c.drinking.ambient(t),(a,'heavy'))
            t.engine.npc_busted[0]=True
            t.engine.hand_number+=3
            self.assertIsNone(c.drinking.ambient(t))
        with patch('solitaireplus.games.poker.wild_west_dialogue.load_dialogue',return_value={'heavy':['TEST A','TEST B']}):
            self.assertNotEqual(drink_line(t,a,'heavy'),drink_line(t,a,'heavy'))
        for level,key in ((19,None),(20,'mild'),(30,'moderate'),(59,'moderate'),(60,'heavy'),(79,'heavy'),(80,'extreme')):
            self.assertEqual(chatter_key(level),key)


class ImpairmentTests(unittest.TestCase):
    def test_relative_chance_and_sober_noise(self):
        for level,value in [(0,0),(20,0),(25,.025),(30,.05),(40,.10),(50,.15),(60,.22),(70,.30),(75,.45),(80,.60),(100,.60)]:
            self.assertAlmostEqual(impairment(level),value)
        self.assertAlmostEqual(dealer_error_probability(100),.072)
        for skill in (.25,.85):
            p=large_error_probability(skill)
            samples=[-1+(i+.5)/5000 for i in range(10000)]
            self.assertTrue(all(appraisal_noise(x,1,skill,0)==x for x in samples))
            before=sum(abs(x)>1-p for x in samples)/len(samples)
            after=sum(abs(appraisal_noise(x,1,skill,.6))>1-p for x in samples)/len(samples)
            self.assertAlmostEqual(after,before*1.6,delta=.0006)
    def test_real_ai_context_and_legal_paired_decisions(self):
        t,_,_=fixture(); game=t.engine; a=t.controller.npc_ids[0]
        c=game.build_npc_ai_context(0,strength=.37)
        self.assertEqual(c['wild_west_impairment'],0)
        t.controller.drinking.state(a).level=100
        d=game.build_npc_ai_context(0,strength=.37)
        self.assertEqual(d['wild_west_impairment'],.6)
        self.assertEqual({k:v for k,v in c.items() if k!='wild_west_impairment'},
                         {k:v for k,v in d.items() if k!='wild_west_impairment'})
        different=0
        for seed in range(800):
            strength=(.15,.45,.60,.75)[seed%4]
            first=decide_poker_action('timid',dict(c,hand_strength=strength,amount_to_call=20,pot=100),random.Random(seed))
            second=decide_poker_action('timid',dict(d,hand_strength=strength,amount_to_call=20,pot=100),random.Random(seed))
            self.assertIn(second['action'],('check','call','fold','bet','raise','all_in'))
            different+=first['action']!=second['action']
        self.assertGreater(different,0)
    def test_live_dealer_error_path(self):
        for level,expected in [(0,False),(100,True)]:
            t=table(); g=t.engine
            g.deal=None; g.dealer_index=1; g.hand_dealing_style='hybrid'
            g.hand_seat_indexes=list(range(5))
            g.deck=[dict(rank=str(i),suit='TEST') for i in range(20)]
            t.controller.drinking.state(t.controller.npc_ids[0]).level=level
            # Force a roll between sober .045 and impaired .072.
            with patch.object(g.deal_rng,'random',return_value=.06):
                with patch.object(g,'commit_deal',return_value=True):
                    g.begin_deal('preflop')
            self.assertEqual(g.npc_deal_error,expected)


class AuthoringTests(unittest.TestCase):
    def test_pool_contract_and_seed(self):
        data=read_section(BOOKS,'intoxication.json')
        _valid_section('intoxication.json',data,True)
        descriptions=read_section(BOOKS,'dealing_descriptions.json')
        _valid_section('dealing_descriptions.json',descriptions,True)
        with self.assertRaises(ValueError):
            _valid_section('intoxication.json',{**data,'mild':['{taget}']},True)
        with self.assertRaises(ValueError):
            _valid_section('dealing_descriptions.json',{**descriptions,'hybrid':['hi']},True)
        recovery=json.loads((ROOT/'data/wild_west_dialogue_recovery.json').read_text(encoding='utf-8'))
        self.assertEqual(sum(map(len,recovery['intoxication.json'].values())),24)
        _valid_section('intoxication.json',recovery['intoxication.json'],True)
        _valid_section('dealing_descriptions.json',recovery['dealing_descriptions.json'],True)
    def test_single_physical_json_error_and_invalid_field(self):
        with tempfile.TemporaryDirectory() as path:
            root=Path(path)
            folder=root/BOOKS.relative_to(ROOT)
            shutil.copytree(BOOKS,folder)
            (root/'data').mkdir()
            shutil.copy2(ROOT/'data/wild_west_npcs.json',root/'data')
            file=folder/'wild_west_dialogue.json'
            original=file.read_text(encoding='utf-8')
            file.write_text('{"invalid":[1,]}',encoding='utf-8')
            errors,warnings,placeholders=audit(root)
            self.assertEqual(len(errors),1,errors)
            self.assertTrue(errors[0].startswith('wild_west_dialogue.json:'))
            data=json.loads(original)
            data['intoxication']['entries']['mild']['dialogue']=['{taget}']
            file.write_text(json.dumps(data),encoding='utf-8')
            errors,_,_=audit(root)
            self.assertTrue(any('intoxication.mild' in line and 'taget' in line for line in errors),errors)


try:
    import pygame
except ImportError:
    pygame=None

@unittest.skipIf(pygame is None,'pygame-ce not installed')
class SurfaceTests(unittest.TestCase):
    def test_controls_and_recap_hitboxes(self):
        from solitaireplus.games.poker.wild_west_dealing_ui import (DealerPanel, LIVE_REPAIR,LIVE_TRICKS,SETTINGS,INCIDENTS,STYLE_RECTS,DESCRIPTION_RECT,SETUP_PANEL,SETUP_BACK,ROSTER_BUTTON,PRACTICE,START,ASSISTANCE)
        from solitaireplus.games.poker.wild_west_presentation import WW_FEED_RECT
        from solitaireplus.games.poker.recap import recap_open_rect,get_recap_action,OPEN
        from solitaireplus.games.poker.holdem_ui_state import holdem_action_panel_rect,holdem_next_hand_rect,holdem_options_rect,holdem_exit_rect
        self.assertEqual(LIVE_REPAIR.w,388)
        controls=[*LIVE_TRICKS.values(),LIVE_REPAIR]
        for i,r in enumerate(controls):
            self.assertTrue(holdem_action_panel_rect.contains(r))
            self.assertFalse(any(r.colliderect(q) for q in controls[i+1:]))
        nav=[SETTINGS,INCIDENTS,holdem_options_rect,holdem_exit_rect]
        for i,r in enumerate(nav): self.assertFalse(any(r.colliderect(q) for q in nav[i+1:]))
        setup=[*STYLE_RECTS.values(),DESCRIPTION_RECT,SETUP_BACK,ROSTER_BUTTON,PRACTICE,START,ASSISTANCE]
        for i,r in enumerate(setup):
            self.assertTrue(SETUP_PANEL.contains(r))
            self.assertFalse(any(r.colliderect(q) for q in setup[i+1:]))
        g=SimpleNamespace(hand_complete=True,wild_west_mode=True,recap_open=False)
        rect=recap_open_rect(g)
        self.assertFalse(rect.colliderect(WW_FEED_RECT))
        self.assertFalse(rect.colliderect(holdem_next_hand_rect))
        self.assertEqual(get_recap_action(rect.center,g),'recap_open')
        del g.wild_west_mode
        self.assertEqual(recap_open_rect(g),OPEN)
        t=table(); t.engine.start_hand()
        p=DealerPanel(mode='')
        down=SimpleNamespace(type=pygame.MOUSEBUTTONDOWN,button=1)
        self.assertEqual(p.action(down,LIVE_REPAIR.center,t.engine.deal,'realistic'),('repair',None))
    def test_long_description_render_and_scroll(self):
        from solitaireplus.games.poker.wild_west_dealing_ui import DealerPanel
        pygame.font.init()
        t=table(); panel=DealerPanel()
        surf=pygame.Surface((1366,768))
        before=surf.get_clip()
        with patch('solitaireplus.games.poker.wild_west_dialogue.dialogue_message',return_value=('TEST description\n'*25)),patch('solitaireplus.npc.game_portraits.get_npc_portrait_surface',return_value=None):
            panel.render_setup(surf,None,t.engine,'custom')
            self.assertGreater(panel.description_max,0)
            panel.description_offset=100
            panel.render_setup(surf,None,t.engine,'custom')
            self.assertEqual(panel.description_offset,panel.description_max)
            self.assertEqual(surf.get_clip(),before)


if __name__=='__main__':
    unittest.main()
