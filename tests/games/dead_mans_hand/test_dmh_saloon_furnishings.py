import unittest
from solitaireplus.games.dead_mans_hand import levels, saloon_furnishings as f

class SaloonFurnishingTests(unittest.TestCase):
    def test_furnishing_tiles(self):
        level = levels.LEVELS[1]
        for (x, y), kind in f._FURNISHINGS.items():
            tile = levels.wall_at(level, x+.5, y+.5)
            self.assertEqual(f.furnishing_at(level, tile, x, y), kind)
        self.assertEqual(len(f._FURNISHINGS), 16)

    def test_other_maps_and_wrong_tiles(self):
        self.assertIsNone(f.furnishing_at(levels.LEVELS[0], "5", 8, 2))
        self.assertIsNone(f.furnishing_at(levels.LEVELS[1], "4", 8, 2))
        self.assertIsNone(f.furnishing_at(levels.LEVELS[1], "5", 1, 1))

    def test_texture_faces(self):
        import pygame
        signatures = set()
        for kind in f.TOP_COLORS:
            surface = f.make_texture(kind)
            self.assertEqual(surface.get_size(), (64, 64))
            signatures.add(pygame.image.tobytes(surface, "RGB"))
        self.assertEqual(len(signatures), 4)
