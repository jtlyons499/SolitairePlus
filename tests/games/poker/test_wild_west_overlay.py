import unittest
from types import SimpleNamespace
from solitaireplus.games.poker.wild_west_overlay import draw_saloon_hud


class WildWestOverlayTests(unittest.TestCase):
    def test_render_to_surface(self):
        try:
            import pygame
        except ImportError:
            self.skipTest("pygame not installed")
        pygame.font.init()
        canvas = pygame.Surface((1280, 720))
        view = SimpleNamespace(
            survivors=4, table_tension=60, player_trust=75, player_mistakes=20
        )
        rect = draw_saloon_hud(canvas, view, pygame_module=pygame)
        self.assertLessEqual(rect.right, 1280)
        self.assertGreater(rect.width, 200)

    def test_import_without_pygame(self):
        self.assertTrue(callable(draw_saloon_hud))


if __name__ == "__main__":
    unittest.main()
