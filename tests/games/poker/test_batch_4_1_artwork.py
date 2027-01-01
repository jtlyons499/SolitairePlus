"""Artwork Quality regression tests, using temporary app settings and card art."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pygame

from solitaireplus.app import state
from solitaireplus.app.app_settings import AppSettings
from solitaireplus.games.poker import card_art, holdem_ui_options as poker_options
from solitaireplus.menus import options_screen


class ArtworkQualityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'app_settings.json'
        self.settings = AppSettings(self.path)
        self.addCleanup(card_art._original_card.cache_clear)
        self.addCleanup(card_art._original_fronts.cache_clear)
        pygame.display.init()
        pygame.font.init()
        pygame.display.set_mode((1, 1))
        previous = state.poker_artwork_quality
        self.addCleanup(setattr, state, 'poker_artwork_quality', previous)
        state.poker_artwork_quality = 'original'
        patcher = patch.object(options_screen, 'app_settings', self.settings)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_default_and_invalid_values(self):
        self.assertEqual(self.settings.get('poker_artwork_quality'), 'original')
        for invalid in (None, 'unknown', [], {}):
            self.path.write_text(json.dumps({'poker_artwork_quality': invalid}))
            self.assertEqual(AppSettings(self.path).get('poker_artwork_quality'), 'original')
        self.path.write_text(json.dumps({'music_mode': 'off'}))
        legacy = AppSettings(self.path)
        self.assertEqual(legacy.get('poker_artwork_quality'), 'original')
        self.assertEqual(legacy.get('music_mode'), 'off')

    def test_clicks_from_both_menus_persist_immediately(self):
        self.settings.update({'music_mode': 'off'})
        with patch.object(options_screen, 'sounds', SimpleNamespace(audio=Mock())), \
             patch.object(state, 'game_mouse_pos', options_screen.artwork_crusty_rect.center, create=True):
            options_screen.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1))
        self.assertEqual(state.poker_artwork_quality, 'crusty')
        self.assertEqual(AppSettings(self.path).get('poker_artwork_quality'), 'crusty')
        with patch.object(state, 'holdem_options_open', True):
            self.assertTrue(poker_options.handle_holdem_options_click(
                poker_options.holdem_artwork_original_rect.center))
        self.assertEqual(state.poker_artwork_quality, 'original')
        self.assertEqual(AppSettings(self.path).get('poker_artwork_quality'), 'original')
        self.assertEqual(AppSettings(self.path).get('music_mode'), 'off')

    def test_restore_saved_quality(self):
        options_screen.set_poker_artwork_quality('crusty')
        state.poker_artwork_quality = 'original'
        with patch.object(options_screen, 'sounds', SimpleNamespace(audio=Mock())), \
             patch.object(options_screen, 'app_settings', AppSettings(self.path)):
            options_screen.apply_saved_app_settings()
        self.assertEqual(state.poker_artwork_quality, 'crusty')

    def test_two_modes_return_correct_surfaces_and_selected_back(self):
        legacy_face, legacy_back = pygame.Surface((40, 56)), pygame.Surface((40, 56))
        native_face, native_back = pygame.Surface((150, 210)), pygame.Surface((150, 210))
        game = SimpleNamespace(card_fronts={'AS': legacy_face}, selected_card_back='back_red',
                               card_backs={'back_red': legacy_back},
                               get_card_back_surface=lambda: legacy_back)
        with patch.object(card_art, '_original_fronts', return_value={'AS': native_face}) as faces, \
             patch.object(card_art, '_original_card', return_value=native_back) as back:
            self.assertIs(card_art.poker_card_fronts(game)['AS'], native_face)
            self.assertIs(card_art.poker_card_back(game), native_back)
            self.assertEqual(back.call_args.args[0].name, 'back_red.png')
            options_screen.set_poker_artwork_quality('crusty')
            self.assertIs(card_art.poker_card_fronts(game), game.card_fronts)
            self.assertIs(card_art.poker_card_back(game), legacy_back)
            faces.assert_called_once()
            back.assert_called_once()
            options_screen.set_poker_artwork_quality('original')
            self.assertIs(card_art.poker_card_fronts(game)['AS'], native_face)

    def test_artwork_controls_draw_inside_panels(self):
        surface = pygame.Surface((1366, 768))
        font = pygame.font.Font(None, 34)
        small = pygame.font.Font(None, 22)
        buttons = Mock()
        with patch.object(options_screen, 'fonts', SimpleNamespace(
                option_label_font=font, option_value_font=small, ui_small_font=small)), \
             patch.object(options_screen, 'window', SimpleNamespace(game_surface=surface)), \
             patch.object(options_screen, 'buttons', buttons), \
             patch.object(state, 'game_mouse_pos', None, create=True):
            options_screen.draw_artwork_options_panel()
        calls = buttons.draw_menu_button.call_args_list
        self.assertEqual([c.args[1] for c in calls], ['Crusty', 'Full Res'])
        self.assertEqual([c.kwargs['selected'] for c in calls], [False, True])
        screen_rect = surface.get_rect()
        for r in (options_screen.artwork_crusty_rect, options_screen.artwork_original_rect):
            self.assertTrue(screen_rect.contains(r))
            self.assertFalse(r.colliderect(options_screen.update_now_rect))
        with patch.object(state, 'holdem_options_open', True), \
             patch.object(poker_options, 'draw_modern_button', wraps=poker_options.draw_modern_button) as draw:
            poker_options.draw_holdem_options_overlay(surface, None)
        calls = [c for c in draw.call_args_list if c.args[2] in ('Crusty', 'Full Res')]
        self.assertEqual([c.args[2] for c in calls], ['Crusty', 'Full Res'])
        self.assertEqual([c.kwargs['accent_color'] for c in calls], [None, (70, 95, 125)])
        for r in (poker_options.holdem_artwork_crusty_rect, poker_options.holdem_artwork_original_rect):
            self.assertTrue(poker_options.holdem_options_panel_rect.contains(r))
            self.assertFalse(r.colliderect(poker_options.holdem_chat_popups_toggle_rect))


if __name__ == '__main__':
    unittest.main()
