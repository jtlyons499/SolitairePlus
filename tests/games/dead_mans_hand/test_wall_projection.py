"""Solid wall rooflines must agree with the opaque-wall gameplay model."""
import unittest
from solitaireplus.games.dead_mans_hand import levels


class SolidWallProjectionTests(unittest.TestCase):
    def test_roofline_above_flat_and_bridge_jump(self):
        # The authority permits jump apex plus 0.05 world units of tolerance.
        apex = 3.35 ** 2 / (2 * 8.6) + .05
        for ground in (0, .36, .68, levels.BRIDGE_TOP):
            eye = .5 + ground + apex
            self.assertLess(eye, levels.SOLID_WALL_HEIGHT)
            for depth in (.055, 1, 4, 12, 28):
                for zoom in (1, 2):
                    top, trim, bottom = levels.solid_wall_projection(135, eye, depth, zoom)
                    self.assertLess(top, 135)
                    self.assertLessEqual(top, trim)
                    self.assertLessEqual(trim, bottom)

    def test_ground_edge_unchanged_by_wall_height(self):
        for eye in (.5, 1.15, 2.27):
            for depth in (.01, .055, 1, 6, 28):
                for zoom in (1, 2):
                    _, _, bottom = levels.solid_wall_projection(135, eye, depth, zoom)
                    scale = min(levels.RENDER_HEIGHT * 3, levels.RENDER_HEIGHT * .92 * zoom / max(.055, depth))
                    self.assertEqual(bottom, 135 + round(eye * scale))

    def test_pitch_translation_and_near_plane(self):
        a = levels.solid_wall_projection(135, .5, .001)
        b = levels.solid_wall_projection(175, .5, .055)
        self.assertEqual(tuple(v+40 for v in a), b)
        self.assertLess(a[0], 0)
        self.assertGreater(a[2], levels.RENDER_HEIGHT)

    def test_cover_and_wall_collision_remain_distinct(self):
        level = {"map": ("11111", "1.4.1", "1.7.1", "11111")}
        self.assertEqual(levels.floor_height(level, 2.5, 1.5), .36)
        self.assertEqual(levels.floor_height(level, 2.5, 2.5, levels.BRIDGE_TOP), levels.BRIDGE_TOP)
        self.assertEqual(levels.floor_height(level, .5, 1.5), float("inf"))
        self.assertFalse(levels.shot_line_clear(level, 1.5, 1.5, .5, 1.5, 2.2, 2.2))
        self.assertTrue(levels.shot_line_clear(level, 1.5, 1.5, 3.5, 1.5, 1., 1.))
