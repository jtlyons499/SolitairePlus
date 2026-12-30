"""Batch 16.6: deterministic gunfight mechanics, edited-dialogue migration, isolation."""
from pathlib import Path
import ast
import json
import unittest

from solitaireplus.games.poker.wild_west_166_rules import (
    GunfightReputation, armed_responder_indices, AMMO_CAPACITY,
)
from solitaireplus.games.poker.wild_west_166_shootout import Shootout
from solitaireplus.games.poker.wild_west_dialogue import (
    load_action_data, load_response_data, load_conversations, load_dialogue,
)
from solitaireplus.games.poker.wild_west_saloon import ACTIONS, RESPONSES
from solitaireplus.games.poker.wild_west_social import LINES, SaloonSocial
from solitaireplus.games.poker.wild_west_engine import create_wild_west_table
from solitaireplus.games.poker.wild_west_165_rules import eliminate_gunned_npc

IDS = ['ww_buck', 'ww_clara', 'ww_silas', 'ww_elias']


def table_factory():
    from solitaireplus.games.poker.holdem import TexasHoldemGame
    opponents = [{'id': npc_id, 'name': npc_id} for npc_id in IDS]
    table = create_wild_west_table(opponents, starting_stack=1200, small_blind=10,
                                   npc_ids=IDS, engine_factory=TexasHoldemGame)
    assert table.engine.start_hand()
    return table


class Batch166RulesTests(unittest.TestCase):
    def setUp(self):
        self.table = table_factory()
        self.world = SaloonSocial()
        self.reputation = GunfightReputation()
        self.reputation.initialize(self.table)

    def test_default_attack_is_simultaneous_full_table(self):
        targets, unprovoked = armed_responder_indices(self.table, self.world,
                                                      self.reputation, 0, 'player')
        self.assertTrue(unprovoked)
        self.assertEqual(targets, list(range(4)))

    def test_tension_100_is_one_on_one_and_npc_attack_is_defensive(self):
        self.reputation.personal_tension['ww_buck'] = 100
        self.assertEqual(armed_responder_indices(self.table, self.world,
                          self.reputation, 0,'player'), ([0],False))
        self.assertEqual(armed_responder_indices(self.table, self.world,
                          self.reputation, 1,'npc'), ([1],False))

    def test_love_exemption_and_target_hatred(self):
        social = self.table.controller.social
        social.participants['player'].trust = 87
        social.participants['ww_clara'].distrust['player'] = 9
        self.world.relationships[('ww_silas','ww_buck')] = 12
        social.participants['ww_silas'].distrust['player'] = 45
        targets, unprovoked = armed_responder_indices(self.table,self.world,
                                                      self.reputation,0,'player')
        self.assertTrue(unprovoked)
        self.assertEqual(targets,[0,3])

    def test_eliminated_npcs_are_excluded_and_chips_stay_in_pot(self):
        game=self.table.engine
        pot=game.pot
        eliminate_gunned_npc(self.table, 1)
        self.assertEqual(game.pot, pot)
        self.assertTrue(game.npc_busted[1])
        targets, _ = armed_responder_indices(self.table,self.world,self.reputation,0,'player')
        self.assertEqual(targets,[0,2,3])

    def test_chat_social_pressure_and_notoriety(self):
        self.assertEqual(self.reputation.tension_with('ww_buck'),20)
        self.reputation.after_chat('ww_buck','stare','threat',15)
        self.assertGreaterEqual(self.reputation.tension_with('ww_buck'),34)
        self.reputation.after_chat('ww_buck','whiskey','friendly',-10)
        self.assertLess(self.reputation.tension_with('ww_buck'),35)
        self.assertGreater(self.reputation.notoriety,0)

    def test_ammo_reload_one_hand_recovery_and_new_run(self):
        rep=self.reputation
        rep.start(1, aggressor='player',unprovoked=True)
        self.assertEqual(rep.notoriety,25)
        self.assertFalse(rep.can_confront(1))
        self.assertFalse(rep.can_confront(2))
        self.assertTrue(rep.can_confront(3))
        rep.rounds=2
        self.assertTrue(rep.reload())
        self.assertEqual(rep.rounds,AMMO_CAPACITY)
        self.assertFalse(rep.reload())
        fresh=GunfightReputation();fresh.initialize(self.table)
        self.assertEqual(fresh.notoriety,0)
        self.assertEqual(fresh.rounds,6)

    def test_after_kill_consequences_and_career_isolation(self):
        rep=self.reputation
        rep.register_kill(self.table,'ww_buck','player')
        self.assertEqual(rep.notoriety,20)
        self.assertGreater(self.table.controller.social.participants['ww_silas'].distrust['player'],50)
        self.assertFalse(self.table.engine.career_session_rated)
        self.assertIsNone(self.table.engine.learning_store)
        self.assertEqual(self.table.engine.rating_game_key,'wild_west_holdem')


class ShootoutStateTests(unittest.TestCase):
    def new(self, targets=(0,1,2), ammo=6, start=1000, unprovoked=True):
        return Shootout(list(targets),{i: f'NPC {i}' for i in targets},'player',
                        start,1,50,65,40,ammo,unprovoked)

    def find_hit_at(self, s, target, start, stop):
        center=s.target_positions()[target]
        return next((ms for ms in range(start,stop) if
                     abs(s.crosshair_x(ms)-center)<=s.hit_radius()//2),None)

    def test_two_point_two_faster_than_old_baseline(self):
        s=self.new()
        old=620+s.tension*2.1-s.trust*1.45
        self.assertGreater(s.speed(),old*2.2)
        self.assertLess(s.speed(),2701)

    def test_continuous_crosshair_multiple_kills(self):
        s=self.new(targets=(0,1,2,3))
        last=1000
        self.assertEqual(s.time_limit_ms(),6500)
        for npc in s.target_indices:
            t=self.find_hit_at(s,npc,last+1,1000+s.time_limit_ms())
            self.assertIsNotNone(t)
            shot=s.fire(t)
            self.assertEqual(shot.outcome,'hit')
            self.assertEqual(shot.target_index,npc)
            last=t
        self.assertTrue(s.hit)
        self.assertEqual(s.ammo,2)
        self.assertFalse(s.timed_out(last))
        self.assertTrue(s.result_ready(last+1350))
        self.assertEqual(s.fire(last+1400).outcome,'ignored')

    def test_single_miss_is_fatal_and_spends_round(self):
        s=self.new(targets=(0,))
        self.assertEqual(s.fire(1000).outcome,'miss')
        self.assertEqual(s.phase,'result')
        self.assertFalse(s.hit)
        self.assertEqual(s.ammo,5)

    def test_zero_ammo_and_timeout(self):
        s=self.new(targets=(0,),ammo=0)
        self.assertEqual(s.fire(1000).outcome,'miss')
        self.assertFalse(s.hit)
        t=self.new(targets=(0,1))
        self.assertFalse(t.timed_out(1000+4499))
        self.assertTrue(t.timed_out(1000+4500))
        t.fail(5500)
        self.assertTrue(t.result_ready(6850))
        expired=self.new(targets=(0,1))
        self.assertEqual(expired.fire(1000+4500).outcome,'miss')
        self.assertEqual(expired.ammo,6)

    def test_last_bullet_hit_with_more_targets_is_failure(self):
        s=self.new(targets=(0,1),ammo=1)
        t=self.find_hit_at(s,0,1001,3000)
        self.assertEqual(s.fire(t).outcome,'hit')
        self.assertEqual(s.phase,'result')
        self.assertFalse(s.hit)

    def test_time_budget_and_aim_radius(self):
        self.assertEqual(self.new((0,),unprovoked=False).time_limit_ms(),3500)
        self.assertEqual(self.new((0,1)).time_limit_ms(),4500)
        self.assertEqual(self.new((0,1,2)).time_limit_ms(),5500)
        self.assertLess(self.new().hit_radius(),70)


class DialogueMigrationTests(unittest.TestCase):
    def test_exact_user_lines_from_python_preserved_in_json(self):
        # The 16.6 source retained the original edited 16.5 literals as safe fallbacks.
        root=Path(__file__).resolve().parents[3] / 'solitaireplus/games/poker'
        tree=ast.parse((root/'wild_west_saloon.py').read_text(encoding='utf8'))
        actions_node=next(node.value for node in tree.body if isinstance(node,ast.Assign)
                          and any(isinstance(t,ast.Name) and t.id=='ACTIONS' for t in node.targets))
        expected=[[ast.literal_eval(v) for v in item.args] for item in actions_node.elts]
        source=json.loads((root/'wild_west_dialogue/player_actions.json').read_text(encoding='utf8'))
        observed=[[row[k] for k in ('key','label','words','category')] for row in source]
        self.assertEqual(expected,observed)
        self.assertEqual(len(ACTIONS),9)
        self.assertEqual(source[1]['words'],ACTIONS[1].words)
        self.assertEqual(tuple(source[0].values()),(ACTIONS[0].key,ACTIONS[0].label,ACTIONS[0].words,ACTIONS[0].category))
        self.assertEqual({k:list(v) for k,v in RESPONSES.items()},
                         json.loads((root/'wild_west_dialogue/npc_responses.json').read_text(encoding='utf8')))
        world=json.loads((root/'wild_west_dialogue/npc_conversations.json').read_text(encoding='utf8'))
        self.assertEqual([tuple(row[k] for k in ('source','target','line','kind')) for row in world],list(LINES))

    def test_malformed_json_falls_back_and_formats_safely(self):
        import tempfile
        from unittest.mock import patch
        from solitaireplus.games.poker import wild_west_dialogue as dialogue
        with tempfile.TemporaryDirectory() as folder, patch.object(dialogue,'DIALOGUE_DIR',Path(folder)):
            Path(folder,'player_actions.json').write_text('{ invalid',encoding='utf8')
            self.assertEqual(dialogue.load_action_data([{'key':'x','label':'X','words':'Y','category':'polite'}]),
                             [{'key':'x','label':'X','words':'Y','category':'polite'}])
            Path(folder,'confrontations.json').write_text('{"msg":"Hello {name}"}',encoding='utf8')
            self.assertEqual(dialogue.dialogue_message('confrontations','msg','other',name='Buck'),'Hello Buck')
            self.assertEqual(dialogue.dialogue_message('confrontations','none','Hello {name}',name='Clara'),'Hello Clara')

    def test_screen_isolation_and_no_career_mutation(self):
        root=Path(__file__).resolve().parents[3]
        src=(root/'solitaireplus/games/poker/wild_west_screen.py').read_text()
        self.assertNotIn('start_texas_holdem_session(',src)
        self.assertNotIn('finish_texas_holdem_session(',src)
        self.assertIn('run.duel.draw(',src)
        self.assertIn('run.pending_draw',src)
        self.assertIn('revolver_reload.wav',src)
        self.assertIn('run.reputation.can_confront',src)


if __name__=='__main__':unittest.main()
