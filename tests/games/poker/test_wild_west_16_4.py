"""Batch 16.4 social isolation, dialogue and in-app launch wiring checks.

No pygame/display is needed for these logic tests; full UI needs Windows QA.
"""
from pathlib import Path
from types import SimpleNamespace
import ast
import unittest

from solitaireplus.games.poker.wild_west_engine import create_wild_west_table
from solitaireplus.games.poker.wild_west_saloon import ACTIONS, speak, can_speak
from solitaireplus.games.poker.wild_west_social import SaloonSocial
from solitaireplus.games.poker.wild_west_actions import resolve_player_action
from solitaireplus.games.poker.wild_west_reactions import record_player_etiquette


NPC_IDS = ['ww_buck', 'ww_clara', 'ww_silas', 'ww_elias']
NPCS = [{'id': i, 'name': name} for i, name in zip(
    NPC_IDS, ['Buck Hollister', 'Clara Hayes', 'Silas Boone', 'Elias Whitmore'])]


class FakeEngine:
    def __init__(self):
        self.hand_number = 0
        self.npc_busted = [False] * 4
        self.npcs = []
        self.npc_stacks = []
        self.player_stack = 0
        self.pot = 0
        self.community_cards = []
        self.dealer_index = 0
        self._due = 0
        self.turn = True
        self.check_success = True

    def start_session(self, opponents, stack, blind):
        self.npcs = opponents
        self.npc_stacks = [stack] * len(opponents)
        self.player_stack = stack
        self.starting_stack = stack
        self.small_blind = blind

    def can_player_act_now(self):
        return self.turn

    def get_player_amount_to_call(self):
        return self._due

    def player_check(self):
        return self.check_success

    def player_fold(self):
        return True

    def player_call(self):
        return self._due > 0

    def player_bet(self, amount):
        return amount > 0

    def player_raise(self, amount):
        return amount > self._due


def new_table():
    return create_wild_west_table(NPCS, starting_stack=2500, small_blind=10,
                                  player_id='player', npc_ids=NPC_IDS,
                                  engine_factory=FakeEngine)


class WildWest16_4Tests(unittest.TestCase):
    def test_private_poker_ratings_and_no_learning_store(self):
        table = new_table()
        game = table.engine
        self.assertEqual(game.rating_game_key, 'wild_west_holdem')
        self.assertFalse(game.career_session_rated)
        self.assertIsNone(game.learning_store)
        self.assertEqual(game.player_stack, 2500)
        self.assertEqual(game.npc_stacks, [2500] * 4)
        self.assertEqual(set(table.controller.social.participants), {'player', *NPC_IDS})

    def test_dialogue_applies_player_meters_and_targeted_distrust_only(self):
        table = new_table()
        player = table.controller.social.participants['player']
        buck = table.controller.social.participants['ww_buck']
        clara = table.controller.social.participants['ww_clara']
        start_tension = table.controller.social.tension
        response = speak(table, 'stare', 'ww_buck')
        self.assertIn('Buck Hollister', response.status)
        self.assertGreater(buck.distrust['player'], 50)
        self.assertEqual(clara.distrust, {})
        self.assertGreater(player.mistakes, 0)
        self.assertGreater(table.controller.social.tension, start_tension)
        before = buck.distrust['player']
        speak(table, 'whiskey', 'ww_buck')
        self.assertLess(buck.distrust['player'], before)
        self.assertGreaterEqual(player.trust, 0)

    def test_dialogue_validation_and_hand_budget(self):
        table = new_table()
        self.assertEqual(len(ACTIONS), 9)
        self.assertFalse(can_speak(0, -1, 0))
        self.assertTrue(can_speak(1, -1, 0))
        self.assertFalse(can_speak(1, 1, 3))
        self.assertTrue(can_speak(2, 1, 3))
        with self.assertRaises(ValueError):
            speak(table, 'not_a_line', 'ww_buck')
        with self.assertRaises(ValueError):
            speak(table, 'tip_hat', 'unknown')
        table.controller.social.participants['ww_buck'].alive = False
        with self.assertRaises(ValueError):
            speak(table, 'tip_hat', 'ww_buck')

    def test_social_relationships_advance_only_on_new_hand(self):
        table = new_table()
        world = SaloonSocial()
        table.engine.hand_number = 1
        first = world.on_new_hand(table)
        self.assertIsNotNone(first)
        self.assertEqual(world.last_hand, 1)
        self.assertEqual(len(world.events), 1)
        self.assertIsNone(world.on_new_hand(table))
        table.engine.hand_number = 2
        self.assertIsNotNone(world.on_new_hand(table))
        self.assertEqual(len(world.events), 2)
        self.assertTrue(any(score != 50 for score in world.relationships.values()))

    def test_illegal_check_changes_mistakes_without_spending_chips(self):
        table = new_table()
        table.engine._due = 100
        table.engine.check_success = False
        stack = table.engine.player_stack
        accepted, message = resolve_player_action(table, 'check')
        self.assertFalse(accepted)
        self.assertIn('Illegal check', message)
        self.assertEqual(table.engine.player_stack, stack)
        self.assertEqual(table.controller.social.participants['player'].mistakes, 16)
        responses = record_player_etiquette(table, 'check', accepted, message)
        self.assertTrue(responses)
        self.assertGreater(table.controller.social.participants['ww_silas'].distrust['player'], 50)

    def test_separate_session_has_independent_meters(self):
        a, b = new_table(), new_table()
        speak(a, 'revolver', 'ww_buck')
        self.assertNotEqual(a.controller.social.tension, b.controller.social.tension)
        self.assertEqual(b.controller.social.participants['player'].mistakes, 0)

    def test_integrated_launch_registration_and_no_career_cashout_call(self):
        root = Path(__file__).resolve().parents[3]
        route = (root / 'solitaireplus/app/loop.py').read_text()
        select = (root / 'solitaireplus/menus/free_play_select.py').read_text()
        names = (root / 'solitaireplus/app/state_names.py').read_text()
        screen = (root / 'solitaireplus/games/poker/wild_west_screen.py').read_text()
        self.assertIn('STATE_WILD_WEST_HOLDEM', names)
        self.assertIn('wild_west_screen', route)
        self.assertIn('wild_west_screen.start()', select)
        self.assertNotIn('start_texas_holdem_session(', screen)
        self.assertNotIn('finish_texas_holdem_session(', screen)
        self.assertNotIn('award_fans_for_cash_win(', screen)
        for file in ('wild_west_screen.py', 'wild_west_presentation.py', 'wild_west_saloon.py'):
            ast.parse((root / 'solitaireplus/games/poker'/file).read_text())


if __name__ == '__main__':
    unittest.main()
