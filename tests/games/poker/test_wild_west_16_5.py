"""Batch 16.5 regression tests: no display / optional author sprites required."""
import ast
import random
from pathlib import Path
import importlib
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from solitaireplus.games.poker.wild_west_engine import create_wild_west_table
from solitaireplus.games.poker.wild_west_actions import resolve_player_action
from solitaireplus.games.poker.wild_west_reactions import opponent_distrust, record_player_etiquette
from solitaireplus.games.poker.wild_west_165_rules import (
    HAND_RANKS, declare_hand, hand_rank, register_fold, should_npc_draw,
    hostility_modifier, eliminate_gunned_npc,
)

IDS = ('ww_buck','ww_clara','ww_silas','ww_elias')
NPCS = [{'id': ident, 'name':ident, 'game_personality': 'balanced'} for ident in IDS]


def new_table():
    result = create_wild_west_table([dict(n) for n in NPCS],
            starting_stack=2500, small_blind=10, npc_ids=list(IDS))
    result.engine.start_hand()
    return result


class WildWest16_5Tests(unittest.TestCase):
    def test_independent_ratings_and_no_career_write(self):
        a, b = new_table(), new_table()
        self.assertIsNone(a.engine.learning_store)
        self.assertFalse(a.engine.career_session_rated)
        self.assertNotEqual(id(a.controller.social), id(b.controller.social))

    def test_illegal_call_and_raise_are_blunders_without_spending_chips(self):
        table = new_table()
        g = table.engine
        g.current_actor = 0
        g.player_has_acted = False
        # Directly call the rules; never gamble with the production renderer.
        player = table.controller.social.participants['player']
        original_stack = g.player_stack
        original_trust = player.trust
        # No bet due: engine must reject call; still counts as etiquette blunder.
        g.current_bet = g.player_round_bet
        accepted, message = resolve_player_action(table, 'call')
        self.assertFalse(accepted)
        self.assertIn('Illegal call!', message)
        self.assertGreater(player.mistakes, 0)
        self.assertLess(player.trust, original_trust)
        self.assertEqual(g.player_stack, original_stack)
        before = player.mistakes
        accepted, message = resolve_player_action(table, 'raise', 1)
        self.assertFalse(accepted)
        self.assertIn('Illegal wager!', message)
        self.assertGreater(player.mistakes, before)
        self.assertEqual(g.player_stack, original_stack)

    def test_no_double_charge_on_new_rules_reaction(self):
        table = new_table()
        g = table.engine
        g.current_actor = 0
        g.player_has_acted = False
        g.current_bet = g.player_round_bet
        accepted, message = resolve_player_action(table, 'call')
        before = dict((ident, value) for ident, value, _ in opponent_distrust(table))
        record_player_etiquette(table, 'call', accepted, message)
        after = dict((ident, value) for ident, value, _ in opponent_distrust(table))
        self.assertEqual(before, after)

    def test_fold_streak_escalates_and_varies_by_disposition(self):
        table = new_table()
        player = table.controller.social.participants['player']
        self.assertIsNone(register_fold(table, 3))
        self.assertEqual(player.trust, 50)
        message = register_fold(table, 4)
        self.assertTrue(isinstance(message,str) and message.strip())
        first = player.trust
        register_fold(table, 8)
        self.assertLess(player.trust, first)
        distrust = dict((ident, value) for ident, value, _ in opponent_distrust(table))
        self.assertGreater(distrust['ww_silas'], distrust['ww_clara'])

    def test_correct_declaration_and_incorrect_declaration_use_real_evaluator(self):
        table = new_table(); game = table.engine
        game.player_hand = [{'rank':'A','suit':'Spades'}, {'rank':'K','suit':'Spades'}]
        game.community_cards = [
            {'rank':'Q','suit':'Spades'}, {'rank':'J','suit':'Spades'},
            {'rank':'10','suit':'Spades'}, {'rank':'3','suit':'Hearts'},
            {'rank':'2','suit':'Clubs'}]
        self.assertEqual(hand_rank(game), 8)
        before = table.controller.social.participants['player'].mistakes
        correct, _ = declare_hand(table, 8)
        self.assertTrue(correct)
        self.assertEqual(table.controller.social.participants['player'].mistakes, before)
        correct, message = declare_hand(table, 0)
        self.assertFalse(correct)
        self.assertIn('Straight Flush', message)
        self.assertGreater(table.controller.social.participants['player'].mistakes, before)
        with self.assertRaises(ValueError):
            declare_hand(table, 9)
        self.assertEqual(len(HAND_RANKS), 9)

    def test_npc_draw_threshold_honors_cooldown_and_personality(self):
        table = new_table()
        table.engine.hand_number = 4
        social = table.controller.social
        social.tension = 91
        social.participants['player'].mistakes = 90
        social.participants['ww_silas'].distrust['player'] = 94
        self.assertTrue(should_npc_draw(table, 'ww_silas', 4, 0))
        self.assertFalse(should_npc_draw(table, 'ww_silas', 4, 4))
        self.assertFalse(should_npc_draw(table, 'ww_clara', 4, 0))
        social.participants['ww_silas'].alive = False
        self.assertFalse(should_npc_draw(table, 'ww_silas', 5, 4))

    def test_distrust_affects_npc_strategy(self):
        table = new_table()
        old = hostility_modifier(table, 'ww_buck')
        table.controller.social.tension = 90
        table.controller.social.participants['ww_buck'].distrust['player'] = 95
        self.assertGreater(hostility_modifier(table, 'ww_buck'), old)

    def test_gunned_npc_remains_eliminated_and_other_players_finish_hand(self):
        from solitaireplus.games.poker.turn_flow import repair_betting_turn
        # This test requires a surviving player for the next-hand assertion.
        # Seed the scenario rather than randomly busting the player at showdown.
        self.addCleanup(random.setstate, random.getstate())
        random.seed(0)
        table = new_table(); game = table.engine
        initial_pot = game.pot
        victim = eliminate_gunned_npc(table, 0)
        self.assertEqual(victim, 'ww_buck')
        self.assertEqual(game.pot, initial_pot)
        self.assertEqual(game.npc_stacks[0], 0)
        self.assertTrue(game.npc_folded[0])
        self.assertFalse(table.controller.social.participants[victim].alive)
        with self.assertRaises(ValueError):
            eliminate_gunned_npc(table, 0)
        for _ in range(300):
            repair_betting_turn(game)
            if game.hand_complete:
                break
            if game.is_betting_round_complete():
                game.advance_after_betting_round()
            elif game.current_actor == 0:
                if game.get_player_amount_to_call(): game.player_call()
                else: game.player_check()
            elif game.current_actor > 0:
                game.run_next_npc_action()
        self.assertTrue(game.hand_complete)
        self.assertTrue(game.start_hand())
        self.assertTrue(game.npc_busted[0])

    def test_sprite_pair_matches_team_and_variant(self):
        with patch.dict(sys.modules, {'pygame': types.ModuleType('pygame')}):
            sys.modules.pop('solitaireplus.games.poker.wild_west_duel', None)
            module = importlib.import_module('solitaireplus.games.poker.wild_west_duel')
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'blue_idle_variant_3.png').write_bytes(b'fake')
            (root / 'blue_death_variant_3.png').write_bytes(b'fake')
            idle, death = module.choose_sprite_pair(folder=root)
            self.assertEqual(idle.name, 'blue_idle_variant_3.png')
            self.assertEqual(death.name, 'blue_death_variant_3.png')
        self.assertEqual(module.choose_sprite_pair(folder=Path('/a/nonexistent/asset/folder')),
                         (None, None))

    def test_duel_speed_timing_hit_miss_and_expiry(self):
        with patch.dict(sys.modules, {'pygame': types.ModuleType('pygame')}):
            sys.modules.pop('solitaireplus.games.poker.wild_west_duel', None)
            module = importlib.import_module('solitaireplus.games.poker.wild_west_duel')
        fast = module.Duel(0, 'npc', 1000, 1, 20, 90, 'Buck',
                           Path('/nonexistent/idle.png'), None)
        slow = module.Duel(0, 'player', 1000, 5, 95, 5, 'Buck',
                           Path('/nonexistent/idle.png'), None)
        self.assertGreater(fast.speed(), slow.speed())
        hit_at = 1000 + round(390 / fast.speed() * 1000)
        self.assertTrue(fast.fire(hit_at))
        self.assertIsNone(fast.fire(hit_at + 10))
        self.assertTrue(fast.result_ready(hit_at + 1400))
        self.assertFalse(slow.fire(1000))
        self.assertFalse(slow.hit)
        timeout = module.Duel(0, 'npc', 1000, 1, 50, 50, 'Buck',
                              Path('/nonexistent/idle.png'), None)
        self.assertFalse(timeout.timed_out(6500))
        self.assertTrue(timeout.timed_out(6700))

    def test_screen_scoped_to_free_play_and_guarded_ui(self):
        root = Path(__file__).resolve().parents[3]
        screen = (root/'solitaireplus/games/poker/wild_west_screen.py').read_text()
        ui = (root/'solitaireplus/games/poker/holdem_ui.py').read_text()
        presentation = (root/'solitaireplus/games/poker/wild_west_presentation.py').read_text()
        ast.parse(screen)
        self.assertNotIn('finish_texas_holdem_session(', screen)
        self.assertNotIn('start_texas_holdem_session(', screen)
        self.assertIn('declaration_pending', screen)
        self.assertIn('run.duel.draw(', screen)
        self.assertIn('wild_west_mode', ui)
        self.assertIn("'Quick Chat'", presentation)
        self.assertIn('BLUNDERS', presentation)
        self.assertNotIn('HOVER NPCs', presentation)
        self.assertNotIn("f'CALL ${amount:,}'", presentation)

if __name__ == '__main__':
    unittest.main()
