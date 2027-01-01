import json
import tempfile
from pathlib import Path
from unittest.mock import patch
import unittest
from solitaireplus.games.poker import wild_west_dialogue as d
from solitaireplus.games.poker.wild_west_social import SaloonSocial
from solitaireplus.games.poker.wild_west_saloon import speak

class UniversalPoolTests(unittest.TestCase):
    def test_rotation_deduplicates_excludes_placeholders_and_accepts_scalar(self):
        r=d.DialogueRotation()
        self.assertEqual([r.select('a','b',['A','A','B','[X - PLACEHOLDER]']) for _ in range(6)],['A','B','A','B','A','B'])
        self.assertEqual(r.select('a','c','ONE'),'ONE')
        self.assertEqual(r.select('a','d',None),None)
    def test_message_pool_and_non_consuming_preview(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(d,'DIALOGUE_DIR',Path(tmp)):
            Path(tmp,'confrontations.json').write_text(json.dumps({'player_draw':['A {name}','B {name}']}))
            r=d.DialogueRotation()
            self.assertEqual(d.dialogue_message('confrontations','player_draw','F',rotation=r,name='NPC'),'A NPC')
            for _ in range(20):
                self.assertEqual(d.dialogue_message('confrontations','player_draw','F',rotation=r,preview=True,name='NPC'),'A NPC')
            self.assertEqual(d.dialogue_message('confrontations','player_draw','F',rotation=r,name='NPC'),'B NPC')
    def test_generic_row_defaults(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(d,'DIALOGUE_DIR',Path(tmp)):
            Path(tmp,'npc_conversations.json').write_text(json.dumps([{'kind':'praise','line':['A','B']}]))
            self.assertEqual(d.load_conversations([]),[{'kind':'praise','line':['A','B'],'source':'*','target':'*','relationship':'friendly'}])

    def make_table(self):
        from solitaireplus.games.poker.wild_west_engine import create_wild_west_table
        from solitaireplus.games.poker.wild_west_roster import select_roster,DEFAULT_CONFIG
        rows=select_roster(DEFAULT_CONFIG)
        t=create_wild_west_table(rows,npc_ids=[r['id'] for r in rows],starting_stack=2500)
        t.engine.start_hand()
        t.controller.psychology.lines={}
        return t

    def test_player_and_context_pools(self):
        from solitaireplus.games.poker.wild_west_saloon import ACTION_BY_KEY,SaloonAction
        t=self.make_table(); npc=t.controller.npc_ids[0]
        t.controller.psychology.lines={'*|tip_hat|*|*|*':['REPLY 1','REPLY 2']}
        with patch.dict(ACTION_BY_KEY,{'tip_hat':SaloonAction('tip_hat','TEST',['PLAYER 1','PLAYER 2'],'polite')}):
            observed=[speak(t,'tip_hat',npc) for _ in range(4)]
        self.assertEqual([v.player_line for v in observed],['PLAYER 1','PLAYER 2','PLAYER 1','PLAYER 2'])
        self.assertEqual([v.reply_line for v in observed],['REPLY 1','REPLY 2','REPLY 1','REPLY 2'])

    def test_generic_relationship_filters_and_no_repeat(self):
        t=self.make_table(); a,b,c,e=t.controller.npc_ids
        w=SaloonSocial(); w.relationships[(a,b)]=90; w.relationships[(b,a)]=10
        with patch('solitaireplus.games.poker.wild_west_social.LINES',(
            ('*','*',['FRIENDLY A {target}','FRIENDLY B {target}'],'praise','friendly'),)):
            first=w.on_new_hand(t)
            self.assertEqual(w.last_speaker,a)
            self.assertIn(t.engine.npcs[1]['name'],first)
            self.assertGreater(w.relationship(a,b),90)
            t.engine.hand_number+=1
            second=w.on_new_hand(t)
            self.assertNotEqual(first,second)
        t.engine.hand_number+=1
        # The reverse opinion remains hostile despite the asymmetrical friendly link.
        with patch('solitaireplus.games.poker.wild_west_social.LINES',(
            ('*','*','HOSTILE {target}','accuse','hostile'),)):
            seen=w.on_new_hand(t)
            self.assertEqual(w.last_speaker,b)
            self.assertEqual(seen,'HOSTILE '+t.engine.npcs[0]['name'])
        t.engine.hand_number+=1
        t.controller.social.participants[b].alive=False
        with patch('solitaireplus.games.poker.wild_west_social.LINES',(
            ('*','*','HOSTILE {target}','accuse','hostile'),)):
            w.on_new_hand(t)
            self.assertNotEqual(w.last_speaker,b)
