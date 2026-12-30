import unittest
from tools.play_wild_west_holdem import new_table, next_hand_or_restart


class WildWestNextHandTests(unittest.TestCase):
    def test_eliminated_player_starts_new_run(self):
        table = new_table()
        game = table.engine
        game.player_stack = 0
        game.hand_complete = True
        result, note = next_hand_or_restart(table)
        self.assertIsNot(result, table)
        self.assertGreater(result.engine.player_stack, 0)
        self.assertTrue(result.engine.hand_number >= 1)
        self.assertIn('eliminated', note)
        self.assertIsNone(result.engine.learning_store)

    def test_surviving_player_keeps_session_chips(self):
        table = new_table()
        game = table.engine
        game.hand_complete = True
        game.player_stack = 1400
        game.npc_stacks = [800, 900, 950, 950]
        game.npc_busted = [False]*4
        result, note = next_hand_or_restart(table)
        self.assertIs(result, table)
        self.assertEqual(game.hand_number, 1)
        self.assertIn('New hand', note)
        self.assertLessEqual(game.player_stack, 1400)  # blinds may be posted

    def test_winning_table_starts_fresh_run(self):
        table = new_table()
        game = table.engine
        game.hand_complete = True
        game.npc_stacks = [0]*4
        game.npc_busted = [True]*4
        result, note = next_hand_or_restart(table)
        self.assertIsNot(result, table)
        self.assertIn('Last outlaw', note)
        self.assertIsNone(result.engine.learning_store)

    def test_cannot_skip_active_hand(self):
        table = new_table()
        table.engine.hand_complete = False
        result, note = next_hand_or_restart(table)
        self.assertIs(result, table)
        self.assertIn('Wait', note)

if __name__ == '__main__':
    unittest.main()
