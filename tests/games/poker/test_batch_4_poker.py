"""Targeted regressions for native poker artwork and cash-out pressure."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pygame

from solitaireplus.career import poker_playoffs
from solitaireplus.games.poker import card_art, holdem_equity


class NativeCardArtTests(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        pygame.display.set_mode((1, 1))
        self.addCleanup(pygame.display.quit)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.addCleanup(card_art._original_card.cache_clear)
        self.addCleanup(card_art._original_fronts.cache_clear)
        patcher = patch.object(card_art.paths, 'asset', side_effect=self.root.joinpath)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.fallback = pygame.Surface((40, 56))
        self.game = SimpleNamespace(card_fronts={'AS': self.fallback, '2C': self.fallback},
                                    selected_card_back='back_red',
                                    card_backs={'back_red': self.fallback,
                                                'back_cyan': self.fallback})
        self.game.get_card_back_surface = lambda: self.game.card_backs[self.game.selected_card_back]

    def make_png(self, relative, color):
        image = pygame.Surface((150, 210), pygame.SRCALPHA)
        image.fill(color)
        output = self.root / relative
        output.parent.mkdir(parents=True, exist_ok=True)
        pygame.image.save(image, output)

    def test_faces_use_original_dimensions_and_keep_fallback(self):
        self.make_png('cards/fronts/AS.png', (55, 90, 123, 255))
        first = card_art.poker_card_fronts(self.game)
        self.assertEqual(first['AS'].get_size(), (150, 210))
        self.assertEqual(first['AS'].get_at((1, 1)), (55, 90, 123, 255))
        self.assertIs(first['2C'], self.fallback)
        self.assertIs(self.game.card_fronts['AS'], self.fallback)
        with patch.object(pygame.image, 'load', side_effect=AssertionError('reloaded')):
            self.assertIs(card_art.poker_card_fronts(self.game)['AS'], first['AS'])

    def test_selected_back_switches_and_missing_back_falls_back(self):
        self.make_png('cards/backs/back_red.png', (255, 0, 0, 255))
        self.make_png('cards/backs/back_cyan.png', (0, 255, 255, 255))
        self.assertEqual(card_art.poker_card_back(self.game).get_at((0, 0)), (255, 0, 0, 255))
        self.game.selected_card_back = 'back_cyan'
        self.assertEqual(card_art.poker_card_back(self.game).get_at((0, 0)), (0, 255, 255, 255))
        self.game.selected_card_back = 'back_default'
        self.game.card_backs['back_default'] = self.fallback
        self.assertIs(card_art.poker_card_back(self.game), self.fallback)

    def test_corrupt_art_is_nonfatal(self):
        path = self.root / 'cards/fronts/AS.png'
        path.parent.mkdir(parents=True)
        path.write_bytes(b'not an image')
        self.assertIs(card_art.poker_card_fronts(self.game)['AS'], self.fallback)


class CashoutPressureTests(unittest.TestCase):
    def decision(self, round_number, hand, *, equity=.66, action='check',
                 stacks=(26000, 25000, 25000, 25000, 24000), **overrides):
        context = dict(can_raise=True, minimum_open_bet=250, amount_to_call=0,
                       stack=25000, pot=1500, current_bet=0)
        context.update(overrides)
        return holdem_equity.tournament_decision(
            {'action': action, 'bluff': False}, context, equity,
            round_number, hand, stacks, 1)

    def test_exact_three_hand_window_all_rounds(self):
        for round_number in range(1, 9):
            minimum, maximum = poker_playoffs.hand_limits(round_number)
            with self.subTest(round=round_number):
                for hand in range(minimum-3, minimum):
                    # .60 is too weak for the original final-urgency raise.
                    if hand == minimum-1:
                        self.assertEqual(self.decision(round_number, hand, equity=.60)['action'], 'bet')
                    else:
                        self.assertEqual(self.decision(round_number, hand, equity=.64)['action'], 'bet')
                for hand in (minimum-4, minimum, minimum+1):
                    self.assertEqual(self.decision(round_number, hand, equity=.60)['action'], 'check')
                self.assertAlmostEqual(self.decision(round_number, maximum)['tournament_urgency'], 1.0)

    def test_pressure_ramps_gradually(self):
        self.assertEqual(self.decision(3, 17, equity=.60)['action'], 'check')
        self.assertEqual(self.decision(3, 18, equity=.60)['action'], 'check')
        self.assertEqual(self.decision(3, 19, equity=.60)['action'], 'bet')

    def test_no_forced_bluffs_or_illegal_raises(self):
        self.assertEqual(self.decision(3, 19, equity=.30)['action'], 'check')
        self.assertEqual(self.decision(3, 19, can_raise=False)['action'], 'check')
        self.assertEqual(self.decision(3, 19, action='fold')['action'], 'fold')
        self.assertEqual(self.decision(3, 19, equity_sidepot_risk=True)['action'], 'check')
        self.assertEqual(self.decision(3, 19, stacks=(20000, 65000, 20000, 10000, 10000),
                                       equity=.60)['action'], 'check')

    def test_value_raise_and_expensive_call_safeguards(self):
        self.assertEqual(self.decision(3, 19, action='call', amount_to_call=250,
                                       current_bet=250)['action'], 'raise')
        self.assertEqual(self.decision(3, 19, action='call', amount_to_call=5000,
                                       current_bet=5000)['action'], 'call')
        self.assertEqual(self.decision(3, 19, action='call', amount_to_call=2500,
                                       current_bet=2500, pot=100)['action'], 'call')

    def test_existing_final_qualification_policy_retained(self):
        self.assertEqual(self.decision(3, 35, equity=.70)['action'], 'bet')
        self.assertEqual(self.decision(3, 35, action='raise', equity=.45,
                                       stacks=(20000, 65000, 20000, 10000, 10000))['action'], 'check')


if __name__ == '__main__':
    unittest.main()
