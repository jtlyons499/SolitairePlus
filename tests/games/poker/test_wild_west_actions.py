import unittest
from tools.play_wild_west_holdem import new_table, pump_table
from solitaireplus.games.poker.wild_west_actions import (
    resolve_player_action, player_mistake_warning
)


class WildWestActionsTests(unittest.TestCase):
    def setUp(self):
        self.table = new_table()
        self.game = self.table.engine
        self.assertTrue(self.game.start_hand())
        pump_table(self.game)
        self.person = self.table.controller.social.participants["player"]

    def _force_player_turn(self, owed):
        # This isolates check legality while still using the production engine.
        self.game.current_actor = 0
        self.game.player_has_acted = False
        self.game.player_folded = False
        self.game.player_all_in = False
        self.game.player_busted = False
        self.game.hand_complete = False
        self.game.player_stack = max(1, self.game.player_stack)
        self.game.player_round_bet = 0
        self.game.current_bet = owed

    def test_illegal_check_adds_social_mistakes(self):
        self._force_player_turn(20)
        ok, message = resolve_player_action(self.table, "check")
        self.assertFalse(ok)
        self.assertIn("Illegal check", message)
        self.assertEqual(self.person.mistakes, 16)
        self.assertEqual(self.person.trust, 45)
        self.assertEqual(self.table.controller.social.tension, 27)

    def test_repeated_illegal_checks_clamp_meter(self):
        self._force_player_turn(20)
        for _ in range(8):
            resolve_player_action(self.table, "check")
        self.assertEqual(self.person.mistakes, 100)
        self.assertIn("DANGER", player_mistake_warning(self.table))

    def test_valid_check_grows_trust(self):
        self._force_player_turn(0)
        ok, message = resolve_player_action(self.table, "check")
        self.assertTrue(ok, message)
        self.assertEqual(self.person.mistakes, 0)
        self.assertEqual(self.person.trust, 52)

    def test_out_of_turn_not_penalized(self):
        self._force_player_turn(20)
        ok, _ = resolve_player_action(self.table, "check", player_turn=False)
        self.assertFalse(ok)
        self.assertEqual(self.person.mistakes, 0)

    def test_invalid_amount_not_penalized(self):
        self._force_player_turn(0)
        ok, _ = resolve_player_action(self.table, "raise", "abc")
        self.assertFalse(ok)
        self.assertEqual(self.person.mistakes, 0)

    def test_new_run_has_fresh_social_state(self):
        self._force_player_turn(20)
        resolve_player_action(self.table, "check")
        other = new_table()
        self.assertEqual(other.controller.social.participants["player"].mistakes, 0)


if __name__ == "__main__":
    unittest.main()
