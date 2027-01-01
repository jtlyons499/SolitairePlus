"""Batch 16.15 regressions: deterministic roster, authored pools, recovery, skin."""
import json
from copy import deepcopy
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch
from solitaireplus.games.poker import wild_west_dialogue as d
from solitaireplus.games.poker.wild_west_roster import (
    DEFAULT_CONFIG, DEFAULT_IDS, RosterSelection, select_roster, validate_roster,
)
from solitaireplus.games.poker.wild_west_social import SaloonSocial
from solitaireplus.games.poker.wild_west_dialogue_contract import (
    CONVERSATION_EFFECTS, conversation_context_error, MESSAGE_FIELDS,
)
from solitaireplus.games.poker.wild_west_text_books import read_section
from solitaireplus.games.poker.wild_west_engine import create_wild_west_table

ROOT=Path(__file__).resolve().parents[3]
FOLDER=ROOT/'solitaireplus/games/poker/wild_west_dialogue'

def config():
    c=deepcopy(DEFAULT_CONFIG)
    c['npcs'] += [dict(c['npcs'][0],id='extra'+str(i)) for i in range(6)]
    return c

class RosterTests(unittest.TestCase):
    def test_custom_empty_then_four_and_switch_preserves_draft(self):
        c=config(); original=deepcopy(c)
        s=RosterSelection(c,DEFAULT_IDS)
        s.choose_mode('custom')
        self.assertEqual(s.selected,[])
        self.assertFalse(s.ready)
        for i in DEFAULT_IDS: s.toggle(i)
        s.toggle('extra1')
        self.assertEqual(s.selected,list(DEFAULT_IDS))
        self.assertTrue(s.ready)
        s.choose_mode('random'); s.choose_mode('custom')
        self.assertEqual(s.result()['custom_ids'],list(DEFAULT_IDS))
        self.assertEqual(c,original)

    def test_random_preview_exact_and_reroll_changes_membership(self):
        c=config(); s=RosterSelection(c,DEFAULT_IDS); s.choose_mode('random')
        for seed in range(25):
            old=set(s.visible_ids); s.reroll(random.Random(seed))
            self.assertNotEqual(old,set(s.visible_ids))
            self.assertEqual(len(set(s.visible_ids)),4)
            result=s.result()
            for other_seed in (1,2,3):
                self.assertEqual([r['id'] for r in select_roster(result,random.Random(other_seed))],s.visible_ids)
        result['preview_ids']=['extra1']*4
        with self.assertRaises(ValueError): validate_roster(result)

    def test_exactly_four_roster_reroll_changes_order(self):
        s=RosterSelection(DEFAULT_CONFIG,DEFAULT_IDS); s.choose_mode('random')
        before=s.visible_ids[:]; s.reroll()
        self.assertEqual(set(before),set(s.visible_ids))
        self.assertNotEqual(before,s.visible_ids)

class RecoveryTests(unittest.TestCase):
    def test_corrupt_then_last_valid_then_repair(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(d,'DIALOGUE_DIR',Path(tmp)):
            path=Path(tmp)/'wild_west_interface.json'
            book=json.loads((FOLDER/path.name).read_text())
            row=book['notifications']['entries']['run_over']
            row['dialogue']=['AUTHOR A','AUTHOR B']
            path.write_text(json.dumps(book))
            first=d.load_dialogue('notifications.json',{})
            self.assertEqual(first['run_over'],['AUTHOR A','AUTHOR B'])
            path.write_text('{broken')
            self.assertEqual(d.load_dialogue('notifications.json',{}),first)
            self.assertIn('last valid',d.recovery_status())
            row['dialogue']=['AUTHOR C']
            path.write_text(json.dumps(book))
            self.assertEqual(d.load_dialogue('notifications.json',{})['run_over'],['AUTHOR C'])
            self.assertEqual(d.recovery_status(),'Dialogue: current')

    def test_invalid_fields_and_missing_key_do_not_replace_good(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(d,'DIALOGUE_DIR',Path(tmp)):
            path=Path(tmp)/'wild_west_interface.json'; book=json.loads((FOLDER/path.name).read_text())
            path.write_text(json.dumps(book)); good=d.load_dialogue('notifications.json',{})
            book['notifications']['entries']['run_over']['dialogue']='{invalid_field}'
            path.write_text(json.dumps(book))
            self.assertEqual(d.load_dialogue('notifications.json',{}),good)
            del book['notifications']['entries']['run_over']
            path.write_text(json.dumps(book))
            self.assertEqual(d.load_dialogue('notifications.json',{}),good)

    def test_seed_valid_independent_of_later_author_edits(self):
        seed=json.loads((ROOT/'data/wild_west_dialogue_recovery.json').read_text())
        for filename,section in seed.items():
            d._valid_section(filename,section,True)

    def test_disk_cache_recovers_after_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/'books'; folder.mkdir()
            path=folder/'wild_west_interface.json'
            cache=Path(tmp)/'cache'/'last_valid.json'
            with patch.object(d,'DIALOGUE_DIR',folder),patch.object(d,'_DEFAULT_DIR',folder),patch.object(d,'_cache_path',return_value=cache),patch.object(d,'_GOOD',{}):
                book=json.loads((FOLDER/path.name).read_text())
                book['notifications']['entries']['run_over']['dialogue']='AUTHORED TEST'
                path.write_text(json.dumps(book)); d.load_dialogue('notifications.json',{})
                self.assertTrue(cache.exists()); d._GOOD.clear(); path.write_text('corrupt')
                self.assertEqual(d.load_dialogue('notifications.json',{})['run_over'],'AUTHORED TEST')
                self.assertIn('last valid on disk',d.recovery_status())

class ContextTests(unittest.TestCase):
    def test_new_context_filters_and_directional_effect(self):
        rows=select_roster(DEFAULT_CONFIG)
        t=create_wild_west_table(rows,npc_ids=[r['id'] for r in rows],starting_stack=2500)
        t.engine.start_hand()
        a,b,*_=t.controller.npc_ids
        world=SaloonSocial(); world.relationships[(a,b)]=70
        row=('*','*',['VARIANT A {target}','VARIANT B {target}'],'support','friendly',
             {'phase':'opening','source_mood':'calm','target_mood':'calm','relationship_min':65})
        with patch('solitaireplus.games.poker.wild_west_social.LINES',(row,)),patch('solitaireplus.games.poker.wild_west_social.load_dialogue',return_value={}):
            self.assertIn('VARIANT A',world.on_new_hand(t))
            self.assertEqual(world.last_speaker,a)
            self.assertEqual(world.relationship(a,b),74)
            self.assertEqual(world.relationship(b,a),53)
            self.assertIsNone(world.on_new_hand(t))
            t.engine.hand_number+=1
            # Opening row no longer eligible, so only ambient placeholder may occur.
            self.assertNotIn('VARIANT',world.on_new_hand(t) or '')
        self.assertEqual(len(CONVERSATION_EFFECTS),10)
        self.assertIsNotNone(conversation_context_error({'relationship_min':80,'relationship_max':40}))
        self.assertIsNotNone(conversation_context_error({'source_mood':'invalid'}))

try:
    import pygame
except ImportError:
    pygame=None

@unittest.skipIf(pygame is None,'pygame-ce not installed')
class GraphicsTests(unittest.TestCase):
    def test_portrait_native_cap_and_original(self):
        from solitaireplus.ui import artwork
        from solitaireplus.app import state
        self.assertEqual(artwork.portrait_source_size((64,48)),(64,48))
        self.assertEqual(artwork.portrait_source_size((512,256)),(128,64))
        src=pygame.Surface((64,64))
        for x in range(64):
            for y in range(64): src.set_at((x,y),(x*3,y*3,(x+y)%255))
        with patch.object(state,'poker_artwork_quality','crusty'):
            self.assertEqual(pygame.image.tobytes(artwork.scale_portrait(src,(64,64)),'RGB'),pygame.image.tobytes(src,'RGB'))
        with patch.object(state,'poker_artwork_quality','original'):
            self.assertEqual(pygame.image.tobytes(artwork.scale_portrait(src,(72,72)),'RGB'),pygame.image.tobytes(pygame.transform.smoothscale(src,(72,72)),'RGB'))

    def test_artist_skin_discovery_and_render(self):
        from solitaireplus.games.poker import wild_west_skin as skin
        pygame.display.init(); pygame.display.set_mode((1,1))
        with tempfile.TemporaryDirectory() as tmp,patch.object(skin.paths,'asset',return_value=Path(tmp)):
            skin.texture_paths.cache_clear()
            try:
                asset=Path(tmp)/'wooden_button.png'
                source=pygame.Surface((20,10)); source.fill((96,60,25)); pygame.image.save(source,asset)
                self.assertEqual(skin.texture_paths()['normal'],asset)
                panel=pygame.Surface((200,80))
                skin.button(panel,pygame.Rect(0,0,180,44),'TEST',None)
                self.assertEqual(panel.get_at((8,8))[:3],(96,60,25))
            finally: skin.texture_paths.cache_clear()

if __name__=='__main__': unittest.main()
