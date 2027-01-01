"""Dialogue contract: authored text survives and variants are reachable."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from solitaireplus.games.poker import wild_west_dialogue as dialogue
from solitaireplus.games.poker.wild_west_dialogue_contract import (
    ACTIONS, MESSAGE_FIELDS, VERSION, format_line, valid_context_key,
)
from solitaireplus.games.poker.wild_west_engine import create_wild_west_table
from solitaireplus.games.poker.wild_west_roster import select_roster, DEFAULT_CONFIG
from solitaireplus.games.poker.wild_west_saloon import speak, influence
from solitaireplus.games.poker.wild_west_social import SaloonSocial
from tools.check_wild_west_dialogue import audit


def table():
    rows=select_roster(DEFAULT_CONFIG)
    t=create_wild_west_table(rows,npc_ids=[r['id'] for r in rows],starting_stack=2500)
    t.engine.start_hand()
    t.controller.psychology.lines={}
    return t


class ContractTests(unittest.TestCase):
    def test_contract_retains_all_legacy_message_ids(self):
        self.assertEqual(VERSION,1)
        legacy={'blunders':{'fold_4','fold_6','fold_8','blunder_check','blunder_call','blunder_wager'},
                'confrontations':{'player_draw','npc_draw','unprovoked_warning','recovery','gunfight_hit',
                                  'gunfight_loss','gunfight_win','gunfight_killed','reload','full_ammo'},
                'notifications':{'last_outlaw','run_over','shots_remaining','table_warn'},
                'challenge_dialogue':{'warning','calmed','rejected'}}
        for category,keys in legacy.items():
            self.assertTrue(keys<=MESSAGE_FIELDS[category].keys())
        self.assertIn('draw_revolver',ACTIONS)

    def test_safe_named_fields_preserve_unknown_literal(self):
        self.assertEqual(format_line('TEST {name} {{literal}}',name='NPC'),'TEST NPC {literal}')
        self.assertEqual(format_line('TEST {typo}',name='NPC'),'TEST {typo}')
        self.assertEqual(format_line('TEST {name.__class__}',name='NPC'),'TEST {name.__class__}')

    def test_partial_bad_rows_do_not_erase_other_dialogue(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(dialogue,'DIALOGUE_DIR',Path(tmp)):
            fallback=[dict(key='tip_hat',label='A',words='OLD A',category='polite'),
                      dict(key='joke',label='B',words='OLD B',category='friendly')]
            Path(tmp,'player_actions.json').write_text(json.dumps([
                dict(key='tip_hat',label='A',words='USER TEXT',category='threat'),
                dict(key='joke',label='B',words=None,category='friendly')]))
            actions=dialogue.load_action_data(fallback)
            self.assertEqual(actions[0]['words'],'USER TEXT')
            self.assertEqual(actions[0]['category'],'polite')
            self.assertEqual(actions[1]['words'],'OLD B')
            Path(tmp,'npc_responses.json').write_text(json.dumps({'polite':['ONLY LINE'],'friendly':[None]}))
            response=dialogue.load_response_data({'polite':['A','B','C'],'friendly':['F']})
            self.assertEqual(response,{'polite':['ONLY LINE'],'friendly':['F']})

    def test_all_custom_response_variants_cycle(self):
        t=table()
        npc=t.controller.npc_ids[0]
        t.engine.npcs[0]['responses']={'tip_hat':['TEST A','TEST B','TEST C','TEST D']}
        seen={speak(t,'tip_hat',npc).reply_line for _ in range(4)}
        self.assertEqual(seen,{'TEST A','TEST B','TEST C','TEST D'})

    def test_context_placeholder_does_not_shadow_authored_general(self):
        t=table(); npc=t.controller.npc_ids[0]
        t.controller.psychology.lines={'*|tip_hat|*|*|*':'TEST {name}',
                                       f'{npc}|tip_hat|*|*|*':'[TEST - PLACEHOLDER]'}
        result=speak(t,'tip_hat',npc)
        self.assertEqual(result.reply_line,'TEST '+t.engine.npcs[0]['name'])
        self.assertFalse(valid_context_key('*|tip_hat|angrry|*|*'))

    def test_named_subject_and_multiple_custom_replies(self):
        t=table(); a,b=t.controller.npc_ids[:2]
        t.engine.npcs[0]['responses']={'defend_reply':['TEST {subject}','TEST {listener}']}
        w=SaloonSocial()
        self.assertEqual(influence(t,w,'defend',a,b)[1],'TEST '+t.engine.npcs[1]['name'])
        self.assertEqual(influence(t,w,'defend',a,b)[1],'TEST '+t.engine.npcs[0]['name'])

    def test_ambient_cycles_all_eligible_lines(self):
        t=table(); a,b=t.controller.npc_ids[:2]; w=SaloonSocial()
        with patch('solitaireplus.games.poker.wild_west_social.LINES',(
            (a,b,'TEST A: {target}','calm'),(a,b,'TEST B','calm'),(a,b,'TEST C','calm'))):
            observed=[]
            for hand in (1,2,3):
                t.engine.hand_number=hand
                observed.append(w.on_new_hand(t))
                self.assertEqual(w.last_speaker,a)
            self.assertEqual(len(set(observed)),3)

    def test_checker_reports_duplicate_invalid_and_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); folder=root/'solitaireplus/games/poker/wild_west_dialogue'
            folder.mkdir(parents=True); (root/'data').mkdir()
            (root/'data/wild_west_npcs.json').write_text('{"npcs":[]}')
            (folder/'confrontations.json').write_text('{"npc_draw":"A","npc_draw":"B"}')
            (folder/'notifications.json').write_text('{"shots_remaining":"{typo}"}')
            errors,warnings,_=audit(root)
            self.assertTrue(any('Duplicate JSON key' in x for x in errors))
            self.assertTrue(any('unsupported fields typo' in x for x in errors))
            self.assertTrue(any('last_outlaw' in x for x in warnings))


if __name__=='__main__':
    unittest.main()
