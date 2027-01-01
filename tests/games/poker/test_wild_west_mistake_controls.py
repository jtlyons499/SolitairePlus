import unittest
from pathlib import Path
from tools import play_wild_west_holdem as launcher
from solitaireplus.games.poker.wild_west_actions import resolve_player_action


class WildWestMistakeControlsTests(unittest.TestCase):
    def test_separate_buttons_in_launcher(self):
        source = Path(launcher.__file__).read_text(encoding="utf-8")
        for command in ("'fold'", "'check'", "'call'", "'bet'", "'raise'"):
            self.assertIn("button(buttons[" + command + "]", source)
        self.assertIn("for command in ('fold','check','call','bet','raise')", source)

    def test_illegal_check_still_penalized(self):
        table=launcher.new_table()
        engine=table.engine
        self.assertTrue(engine.start_hand())
        launcher.pump_table(engine)
        engine.current_actor=0
        engine.player_has_acted=False
        engine.player_folded=False
        engine.player_all_in=False
        engine.player_busted=False
        engine.hand_complete=False
        engine.player_round_bet=0
        engine.current_bet=20
        ok, message=resolve_player_action(table,"check")
        self.assertFalse(ok)
        self.assertIn("Illegal check",message)
        self.assertEqual(table.controller.social.participants["player"].mistakes,16)


if __name__=="__main__":unittest.main()
