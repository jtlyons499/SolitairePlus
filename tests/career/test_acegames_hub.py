import os
import unittest
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame
from solitaireplus.career.hub_controls import CareerHubControls

class AceGamesHubTests(unittest.TestCase):
    def setUp(self):
        pygame.font.init()
        self.controls = CareerHubControls()

    def test_panels_fit_sidebar(self):
        c = self.controls
        sidebar = pygame.Rect(0, 615, 320, 153)
        self.assertEqual(c.stats_panel_rect.union(c.games_panel_rect), sidebar)
        self.assertFalse(c.stats_panel_rect.colliderect(c.games_panel_rect))
        self.assertTrue(c.games_panel_rect.contains(c.acegames_rect))

    def test_acegames_hitbox(self):
        c = self.controls
        self.assertEqual(c.get_action(c.acegames_rect.center), "acegames")
        self.assertIsNone(c.get_action(c.stats_panel_rect.center))
        self.assertIsNone(c.get_action((5, 720)))
        self.assertIsNone(c.get_action(None))

    def test_existing_toolbar(self):
        c = self.controls
        for action, rect in c.toolbar_rects.items():
            self.assertFalse(rect.colliderect(c.acegames_rect))
            if action != "skip_to_day":
                self.assertEqual(c.get_action(rect.center), action)
        c.reset()
        self.assertEqual(c.get_action(c.acegames_rect.center), "acegames")
