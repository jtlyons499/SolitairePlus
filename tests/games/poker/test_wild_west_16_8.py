"""Roster, spending, relationship and native table dealing regressions."""
import unittest
import random
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from solitaireplus.games.poker.wild_west_roster import DEFAULT_CONFIG, select_roster, validate_roster, load_roster
from solitaireplus.games.poker.wild_west_engine import create_wild_west_table
from solitaireplus.games.poker.wild_west_dealing_engine import WildWestDealingGame
from solitaireplus.games.poker.wild_west_reactions import disposition_for
from solitaireplus.games.poker.wild_west_saloon import speak, buy_round, influence
from solitaireplus.games.poker.wild_west_social import SaloonSocial


def new_table(config=DEFAULT_CONFIG):
    rows=select_roster(config,random.Random(10))
    return create_wild_west_table(rows,starting_stack=2500,
                                  npc_ids=[r['id'] for r in rows],engine_factory=WildWestDealingGame)


class RosterTests(unittest.TestCase):
    def test_default_and_custom_rosters(self):
        config=deepcopy(DEFAULT_CONFIG)
        extra=deepcopy(config['npcs'][0])
        extra.update(id='ww_test',name='[NAME]',suspicion=2.8,
                     responses={'whiskey':['[CUSTOM RESPONSE]']},skill_tier='elite')
        config['npcs'].append(extra)
        config.update(mode='custom',custom_ids=['ww_test','ww_clara','ww_silas','ww_elias'])
        t=new_table(config)
        self.assertEqual(t.controller.npc_ids[0],'ww_test')
        self.assertEqual(disposition_for(t,'ww_test').suspicion,2.8)
        self.assertEqual(t.engine.npcs[0]['skill_tier'],'elite')
        t.controller.psychology.lines={}  # Isolate roster override from user-authored contextual rules.
        self.assertEqual(speak(t,'whiskey','ww_test').reply_line,'[CUSTOM RESPONSE]')
        self.assertEqual(new_table().controller.npc_ids[0],'ww_buck')

    def test_random_roster_deterministic_and_unique(self):
        config=deepcopy(DEFAULT_CONFIG)
        config['mode']='random'
        config['npcs'].append(dict(config['npcs'][0],id='ww_test'))
        ids=[r['id'] for r in select_roster(config,random.Random(123))]
        self.assertEqual(len(set(ids)),4)
        self.assertEqual(ids,[r['id'] for r in select_roster(config,random.Random(123))])

    def test_invalid_config(self):
        config=deepcopy(DEFAULT_CONFIG)
        config['npcs'][0]['id']=config['npcs'][1]['id']
        with self.assertRaises(ValueError):
            validate_roster(config)
        with TemporaryDirectory() as folder:
            p=Path(folder)/'roster.json'; p.write_text('{')
            self.assertEqual(load_roster(p),DEFAULT_CONFIG)

    def test_whiskey_spends_only_uncommitted_chips(self):
        t=new_table()
        game=t.engine
        game.start_hand()
        original=game.player_stack,game.pot,list(game.npc_stacks)
        speak(t,'whiskey','ww_buck')
        self.assertEqual(game.player_stack,original[0]-5)
        self.assertEqual(game.pot,original[1])
        self.assertEqual(game.npc_stacks,original[2])
        self.assertEqual(game.saloon_expenses,5)

    def test_round_cost_and_no_partial_purchase(self):
        t=new_table()
        t.engine.player_stack=18
        with self.assertRaises(ValueError):
            buy_round(t)
        self.assertEqual(t.engine.player_stack,18)
        self.assertEqual(t.controller.social.participants['ww_buck'].distrust,{})
        t.engine.player_stack=50
        self.assertEqual(len(buy_round(t)),4)
        self.assertEqual(t.engine.player_stack,30)

    def test_rumor_directional_and_reconciliation(self):
        t=new_table()
        w=SaloonSocial()
        influence(t,w,'rumor','ww_buck','ww_clara')
        self.assertLess(w.relationship('ww_buck','ww_clara'),50)
        self.assertEqual(w.relationship('ww_clara','ww_buck'),50)
        before=w.relationship('ww_buck','ww_clara')
        influence(t,w,'reconcile','ww_buck','ww_clara')
        self.assertGreater(w.relationship('ww_buck','ww_clara'),before)
        self.assertGreater(w.relationship('ww_clara','ww_buck'),50)
        with self.assertRaises(ValueError):
            influence(t,w,'rumor','ww_buck','ww_buck')

    def test_session_disposition_not_global(self):
        c=deepcopy(DEFAULT_CONFIG); c['npcs'][0]['aggression']=2.5
        a=new_table(c); b=new_table()
        self.assertEqual(disposition_for(a,'ww_buck').aggression,2.5)
        self.assertEqual(disposition_for(b,'ww_buck').aggression,1.3)

    def test_real_stage_commit_only_after_all_cards(self):
        t=new_table(); game=t.engine; game.start_hand()
        self.assertEqual(game.player_hand,[])
        self.assertEqual(game.npc_hands,[[],[],[],[]])
        deal=game.deal; deal.place(deal.expected)
        self.assertFalse(game.commit_deal())
        self.assertEqual(game.npc_hands,[[],[],[],[]])
        deal.fill(); self.assertTrue(game.commit_deal())
        self.assertEqual(len(game.player_hand),2)

if __name__=='__main__':
    unittest.main()
