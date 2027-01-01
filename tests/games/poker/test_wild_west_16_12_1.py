"""The displayed amount is the actual wager or raise-to target, not a fixed label."""
import unittest
from types import SimpleNamespace
from solitaireplus.games.poker.wild_west_view import betting_button_labels


def game(stack, current_bet, contributed=0):
    return SimpleNamespace(player_stack=stack, current_bet=current_bet,
        get_player_amount_to_call=lambda: max(0,current_bet-contributed),
        get_player_maximum_raise_to=lambda: stack+contributed)


class WagerLabelTests(unittest.TestCase):
    def test_open_bet_tracks_slider_value(self):
        g=game(2500,0)
        self.assertEqual(betting_button_labels(g,20),(('CALL',''),('BET','$20')))
        self.assertEqual(betting_button_labels(g,1250)[1],('BET','$1,250'))

    def test_raise_to_and_actual_call_are_distinct(self):
        g=game(2400,200,100)
        self.assertEqual(betting_button_labels(g,500),(('CALL','$100'),('RAISE TO','$500')))
        self.assertEqual(betting_button_labels(g,2500)[1],('ALL IN TO','$2,500'))

    def test_short_stack_call_uses_remaining_stack_not_round_total(self):
        self.assertEqual(betting_button_labels(game(50,200,100),150),
                         (('CALL','$50'),('ALL-IN CALL','$50')))

    def test_open_all_in_and_zero_stack(self):
        self.assertEqual(betting_button_labels(game(2500,0),2500)[1],('ALL IN','$2,500'))
        self.assertEqual(betting_button_labels(game(0,200,100),100),(('CALL',''),('RAISE TO','')))


if __name__=='__main__':
    unittest.main()
