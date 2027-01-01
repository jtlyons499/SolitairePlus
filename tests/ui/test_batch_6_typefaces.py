"""Shared UI typeface preference and geometry regression tests."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pygame
from solitaireplus.app.app_settings import AppSettings
from solitaireplus.app import state
from solitaireplus.menus import options_screen
from solitaireplus.ui import typefaces


class TypefaceTests(unittest.TestCase):
    def setUp(self):
        pygame.font.init()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "app_settings.json"
        self.settings = AppSettings(self.path)

    def test_legacy_default_and_invalid_preferences(self):
        self.assertEqual(self.settings.get("ui_font_style"), "classic")
        for invalid in (None, "missing", [], {}):
            self.path.write_text(json.dumps({"ui_font_style": invalid, "music_mode": "off"}))
            restored = AppSettings(self.path)
            self.assertEqual(restored.get("ui_font_style"), "classic")
            self.assertEqual(restored.get("music_mode"), "off")

    def test_options_clicks_persist_and_preserve_existing_preferences(self):
        self.settings.update({"music_mode": "off", "poker_artwork_quality": "crusty"})
        with patch.object(options_screen, 'app_settings', self.settings), \
             patch.object(options_screen, 'sounds', SimpleNamespace(audio=Mock())):
            for style, rect in zip(typefaces.STYLES, options_screen.ui_font_rects):
                with patch.object(state, 'game_mouse_pos', rect.center, create=True):
                    options_screen.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1))
                restored = AppSettings(self.path)
                self.assertEqual(restored.get("ui_font_style"), style)
                self.assertEqual(restored.get("music_mode"), "off")
                self.assertEqual(restored.get("poker_artwork_quality"), "crusty")

    def test_font_dimensions_and_classic_pixels(self):
        for size in (16, 20, 22, 24, 27, 34, 42, 60, 72):
            old = pygame.font.SysFont(None, size)
            classic = typefaces.make_ui_font("classic", size)
            self.assertEqual(old.size("Global Rating: 1,234"), classic.size("Global Rating: 1,234"))
            self.assertEqual(pygame.image.tobytes(old.render("0123456789", True, (255,255,255)), "RGBA"),
                             pygame.image.tobytes(classic.render("0123456789", True, (255,255,255)), "RGBA"))
            for style in ("clean", "retro"):
                font = typefaces.make_ui_font(style, size)
                self.assertLessEqual(font.get_height(), old.get_height()+max(3,round(old.get_height()*0.15)))
                for sample in typefaces.PROBES:
                    self.assertLessEqual(font.size(sample)[0], round(old.size(sample)[0]*1.08)+2)
                self.assertTrue(all(metric is not None for metric in font.metrics("0123456789")))
        self.assertIsNot(typefaces.make_ui_font("classic", 24), typefaces.make_ui_font("classic", 24))

    def test_missing_font_falls_back(self):
        with patch.object(typefaces, "_family", return_value=None):
            actual = typefaces.make_ui_font("retro", 27)
        self.assertEqual(actual.size("123456"), pygame.font.SysFont(None, 27).size("123456"))

    def test_too_long_button_is_fitted_and_cached(self):
        font = pygame.font.SysFont(None, 36)
        label = "Foundation + Tableau"
        image = typefaces.button_label(font, label, (90, 30))
        self.assertLessEqual(image.get_width(), 78)
        self.assertLessEqual(image.get_height(), 24)
        self.assertIs(image, typefaces.button_label(font, label, (90, 30)))
        short = typefaces.button_label(font, "OK", (200, 50))
        ordinary = font.render("OK", True, (255, 255, 255))
        self.assertEqual(pygame.image.tobytes(short, "RGBA"), pygame.image.tobytes(ordinary, "RGBA"))

    def test_options_panel_draws_all_three_and_leaves_artwork_alone(self):
        surface = pygame.Surface((1366, 768))
        previews = {style: typefaces.make_ui_font(style, 27) for style in typefaces.STYLES}
        fonts = SimpleNamespace(ui_font_style="classic", ui_font_previews=previews,
                                option_label_font=pygame.font.SysFont(None, 34),
                                ui_small_font=pygame.font.SysFont(None, 24))
        mock_buttons = Mock()
        self.settings.update({"ui_font_style": "clean"})
        with patch.object(options_screen, "fonts", fonts), \
             patch.object(options_screen, "window", SimpleNamespace(game_surface=surface)), \
             patch.object(options_screen, "buttons", mock_buttons), \
             patch.object(options_screen, "app_settings", self.settings), \
             patch.object(state, "game_mouse_pos", None, create=True):
            options_screen.draw_font_options_panel()
        calls = mock_buttons.draw_menu_button.call_args_list
        self.assertEqual([call.args[1] for call in calls], ["Classic", "Clean", "Retro"])
        self.assertEqual([call.kwargs["selected"] for call in calls], [False, True, False])
        for r in options_screen.ui_font_rects:
            self.assertTrue(surface.get_rect().contains(r))
            self.assertFalse(r.colliderect(options_screen.artwork_original_rect))
            self.assertFalse(r.colliderect(options_screen.artwork_crusty_rect))
            self.assertFalse(r.colliderect(options_screen.music_off_rect))
