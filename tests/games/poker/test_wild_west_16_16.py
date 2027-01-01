"""Regression coverage for table actions, metadata, and pregame-only skin."""
from copy import deepcopy
from pathlib import Path
import json
import random
import unittest
from unittest.mock import patch

from solitaireplus.games.poker.wild_west_166_rules import GunfightReputation
from solitaireplus.games.poker.wild_west_dialogue import _valid_section
from solitaireplus.games.poker.wild_west_dialogue_contract import SONG_IDS, TABLE_ACTIONS, TABLE_LABELS, TABLE_REPLY_FIELDS
from solitaireplus.games.poker.wild_west_engine import create_wild_west_table
from solitaireplus.games.poker.wild_west_roster import DEFAULT_CONFIG, validate_roster, select_roster
from solitaireplus.games.poker.wild_west_saloon import WHISKEY_PRICE
from solitaireplus.games.poker.wild_west_table_talk import TableTalk, available, short_name
from solitaireplus.games.poker.wild_west_text_books import read_section
from solitaireplus.games.poker.wild_west_social import SaloonSocial

ROOT=Path(__file__).resolve().parents[3]
BOOKS=ROOT/'solitaireplus/games/poker/wild_west_dialogue'
RANKING=['drunken','robin_hood','beethoven','battle_hymn','old_macdonald','baby_shark']

class AlwaysTalk(random.Random):
    def random(self): return 0.

def fixture():
    rows=select_roster(DEFAULT_CONFIG)
    for i,row in enumerate(rows):
        row.update(aggression=1.,social_type=('chatty','neutral','quiet','neutral')[i],
                   dislikes_smoking=(i%2==0),song_preference=RANKING[:])
    t=create_wild_west_table(rows,npc_ids=[r['id'] for r in rows],starting_stack=2500)
    t.engine.start_hand()
    c=t.controller
    for identity in c.npc_ids:
        c.social.participants[identity].distrust[c.player_id]=50
    c.social.tension=20
    rep=GunfightReputation(); rep.initialize(t)
    return t,rep,TableTalk(AlwaysTalk())

class TableTalkTests(unittest.TestCase):
    def test_actions_and_joke_single_utterance_alive_only(self):
        t,rep,chat=fixture(); ids=t.controller.npc_ids
        t.controller.social.participants[ids[3]].alive=False
        t.engine.npc_busted[2]=True
        initial=t.engine.player_stack
        result=chat.execute(t,rep,'joke')
        self.assertIsInstance(result.player_line,str)
        self.assertEqual([x.npc_id for x in result.reactions],list(ids[:2]))
        self.assertEqual([x.distrust_delta for x in result.reactions],[-3,-2])
        self.assertEqual(t.engine.player_stack,initial)
        self.assertEqual(t.controller.journal.count(ids[0],'table_joke'),1)
        self.assertFalse(available(t,'joke',False,rep))

    def test_whistle_rank_order_and_hostility(self):
        t,rep,chat=fixture(); ids=t.controller.npc_ids
        rep.personal_tension[ids[3]]=70
        result=chat.execute(t,rep,'whistle','drunken')
        self.assertTrue(result.player_line)  # Author may omit the optional song field.
        self.assertEqual(chat._line(t.controller,{'whistle_player':['TEST {song}']},'player','whistle_player',song='Drunken Sailor'),'TEST Drunken Sailor')
        self.assertEqual([x.category for x in result.reactions],['whistle_favorite']*3+['whistle_hostile'])
        self.assertEqual([x.distrust_delta for x in result.reactions],[-3,-3,-3,2])
        other_t,other_rep,other_chat=fixture()
        other=other_chat.execute(other_t,other_rep,'whistle','baby_shark')
        self.assertTrue(all(x.distrust_delta==4 for x in other.reactions))
        with self.assertRaises(ValueError): chat.execute(t,rep,'whistle','invalid')
        self.assertFalse(available(t,'whistle',True,rep,'invalid'))

    def test_smoking_all_contexts_and_permission(self):
        t,rep,chat=fixture(); ids=t.controller.npc_ids
        for identity in ids[2:]: rep.personal_tension[identity]=70
        asked=chat.execute(t,rep,'ask_smoke')
        self.assertEqual([x.category for x in asked.reactions],['ask_smoke_dislike','ask_smoke_accept','ask_smoke_hostile_dislike','ask_smoke_hostile_accept'])
        self.assertTrue(all(x.reply and x.distrust_delta==0 for x in asked.reactions))
        smoked=chat.execute(t,rep,'smoke')
        self.assertEqual([x.category for x in smoked.reactions],['smoke_upset','smoke_accept','smoke_upset','smoke_upset'])
        self.assertEqual([x.distrust_delta for x in smoked.reactions],[4,0,4,2])
        self.assertEqual(chat.smoking_permissions,{})

    def test_philosophy_frontier_and_aggression_override(self):
        t,rep,chat=fixture()
        t.engine.npcs[3]['aggression']=2.
        result=chat.execute(t,rep,'philosophy')
        self.assertEqual([x.category for x in result.reactions],['philosophy_chatty','philosophy_neutral','philosophy_quiet','philosophy_hostile'])
        self.assertEqual([x.distrust_delta for x in result.reactions],[-3,0,2,3])
        other=chat.execute(t,rep,'frontier_tale')
        self.assertEqual([x.distrust_delta for x in other.reactions],[-3,-2,-1,3])
        self.assertNotEqual(other.player_line,result.player_line)

    def test_drum_neutral_and_distrust_override(self):
        t,rep,chat=fixture(); c=t.controller
        c.social.participants[c.npc_ids[1]].distrust[c.player_id]=80
        result=chat.execute(t,rep,'drum')
        self.assertEqual([x.distrust_delta for x in result.reactions],[0,2,0,0])
        self.assertEqual(result.reactions[1].category,'drum_hostile')

    def test_round_payment_price_and_no_hidden_player_rotation(self):
        t,rep,chat=fixture(); initial=t.engine.player_stack
        with patch.object(t.controller.psychology,'refused',return_value=None):
            result=chat.execute(t,rep,'buy_round')
            self.assertEqual(len(result.reactions),4)
            self.assertEqual(result.spent,WHISKEY_PRICE*4)
            self.assertEqual(t.engine.player_stack,initial-result.spent)
            self.assertNotIn((t.controller.player_id,'player:whiskey'),t.controller.dialogue_rotation.counts)
            t.engine.player_stack=WHISKEY_PRICE*4
            self.assertFalse(available(t,'buy_round',True,rep))
            with self.assertRaises(ValueError): chat.execute(t,rep,'buy_round')
            self.assertEqual(t.engine.player_stack,WHISKEY_PRICE*4)

    def test_repeat_fatigue_and_recovery(self):
        t,rep,chat=fixture()
        first=chat.execute(t,rep,'joke')
        second=chat.execute(t,rep,'joke')
        third=chat.execute(t,rep,'joke')
        self.assertNotEqual(first.player_line,second.player_line)
        self.assertNotEqual(second.player_line,third.player_line)
        self.assertLess(abs(third.reactions[1].distrust_delta),abs(first.reactions[1].distrust_delta))
        chat.begin_hand(t.engine.hand_number+3)
        self.assertFalse(chat.fatigue)

    def test_shared_pool_no_chorus_and_placeholder_preference(self):
        chat=TableTalk(AlwaysTalk())
        variants=['[TEST - PLACEHOLDER]','AUTHOR A','AUTHOR B','AUTHOR C']
        replies=[chat._reply(i,'test',variants) for i in ('a','b','c','a','b','c')]
        self.assertEqual(set(replies),{'AUTHOR A','AUTHOR B','AUTHOR C'})
        for a,b in zip(replies,replies[1:]): self.assertNotEqual(a,b)
        self.assertNotEqual(replies[0],replies[3])

    def test_ambient_quiet_speakers_are_throttled(self):
        t,rep,chat=fixture()
        for row in t.engine.npcs: row['social_type']='quiet'
        a,b,*_=t.controller.npc_ids
        row=(a,b,['AUTHOR A','AUTHOR B'],'praise','*',{})
        world=SaloonSocial()
        with patch('solitaireplus.games.poker.wild_west_social.LINES',(row,)),patch('solitaireplus.games.poker.wild_west_social.load_dialogue',return_value={}):
            named=0
            for hand in range(1,21):
                t.engine.hand_number=hand
                named+=bool((world.on_new_hand(t) or '').startswith('AUTHOR'))
        self.assertEqual(named,8)

class AuthoringTests(unittest.TestCase):
    def test_roster_traits_and_rank_validation(self):
        config=json.loads((ROOT/'data/wild_west_npcs.json').read_text(encoding='utf-8'))
        validate_roster(config)
        for row in config['npcs']:
            self.assertEqual(row['song_preference'][-1],'baby_shark')
            self.assertEqual(set(row['song_preference']),set(SONG_IDS))
            self.assertTrue(row['short_name'])
        for key,value in [('social_type','loud'),('dislikes_smoking',1),('song_preference',['drunken']*6)]:
            bad=deepcopy(config); bad['npcs'][0][key]=value
            with self.assertRaises(ValueError): validate_roster(bad)
        self.assertEqual(short_name({'name':'First Last'}),'First')
        self.assertEqual(short_name({'name':'First Last','short_name':'Nickname'}),'Nickname')

    def test_canonical_labels_and_pool_validation(self):
        for section in ('table_interaction_labels','table_interactions'):
            content=read_section(BOOKS,section+'.json')
            _valid_section(section+'.json',content,True)
            self.assertEqual(set(content),set(TABLE_LABELS if section.endswith('labels') else TABLE_REPLY_FIELDS))
        content=read_section(BOOKS,'table_interaction_labels.json')
        content['table_tab']=['A','B']
        with self.assertRaises(ValueError): _valid_section('table_interaction_labels.json',content,True)

try:
    import pygame
except ImportError: pygame=None

@unittest.skipIf(pygame is None,'pygame-ce not installed')
class SurfaceTests(unittest.TestCase):
    def test_table_and_song_hittests_and_native_quickchat(self):
        from solitaireplus.games.poker import wild_west_presentation as p
        for key,rect in p.TABLE_RECTS.items():
            self.assertEqual(p.get_chat_at(rect.center,0,'table'),('table_action',key))
        for key,rect in p.SONG_RECTS.items():
            self.assertEqual(p.get_chat_at(rect.center,0,'songs'),('song',key))
        self.assertEqual(p.get_chat_at(p.SONG_BACK.center,0,'songs'),('tab','table'))
        self.assertEqual(set(p.TABLE_RECTS),set(TABLE_ACTIONS))
        self.assertNotIn('joke',p.DIRECT_RECTS); self.assertNotIn('buy_round',p.DIRECT_RECTS)
        pygame.font.init()
        with patch.object(p,'get_holdem_fonts',return_value={'tiny':pygame.font.Font(None,18)}),patch.object(p,'draw_holdem_glossy_button') as native:
            p._chat_button(pygame.Surface((300,70)),pygame.Rect(0,0,250,45),'Table',None)
            native.assert_called_once()

if __name__=='__main__': unittest.main()
