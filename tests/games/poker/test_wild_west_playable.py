import unittest
from solitaireplus.games.poker.wild_west_engine import create_wild_west_table


class WildWestPlayableTests(unittest.TestCase):
    def test_real_engine_can_deal_and_advance(self):
        from tools.play_wild_west_holdem import OUTLAWS, pump_table
        table=create_wild_west_table(list(OUTLAWS),npc_ids=[o['id'] for o in OUTLAWS])
        game=table.engine
        self.assertIsNone(game.learning_store)
        self.assertEqual(game.rating_game_key,'wild_west_holdem')
        self.assertTrue(game.start_hand())
        status=pump_table(game)
        self.assertIn(status,('player','complete'))
        self.assertEqual(len(game.player_hand),2)
        self.assertGreater(game.pot,0)

    def test_human_fold_resolves_without_career(self):
        from tools.play_wild_west_holdem import OUTLAWS, pump_table
        game=create_wild_west_table(list(OUTLAWS),npc_ids=[o['id'] for o in OUTLAWS]).engine
        game.start_hand()
        status=pump_table(game)
        if status=='player':
            self.assertTrue(game.player_fold())
            self.assertTrue(game.player_folded)
            self.assertIsNone(game.learning_store)
        self.assertIsNone(game.learning_store)

if __name__=='__main__':unittest.main()
