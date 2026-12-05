import unittest
from solitaireplus.games.dead_mans_hand import levels


class SkullSaloonTests(unittest.TestCase):
    def setUp(self):
        self.level = levels.LEVELS[1]

    def test_authored_cover(self):
        self.assertEqual(self.level["name"], "Skull Saloon")
        self.assertEqual(levels.map_size(self.level), (18, 14))
        self.assertEqual(levels.height_at(self.level, 8.5, 2.5), .68)
        self.assertEqual(levels.height_at(self.level, 8.5, 4.5), .36)
        self.assertEqual(levels.wall_at(self.level, 3.5, 6.5), "3")

    def test_all_ground_cells_connected(self):
        rows = self.level["map"]
        reachable = levels._reachable_floor(rows, self.level["player"])
        self.assertEqual(reachable, {(x,y) for y,row in enumerate(rows)
                                    for x,tile in enumerate(row) if tile == "."})
        self.assertGreaterEqual(len(reachable), 130)
        for _, x, y in self.level["enemies"]:
            self.assertIn((int(x),int(y)), reachable)
        self.assertEqual(levels.validate_levels(), [])

    def test_cover_obstructs_expected_shots(self):
        self.assertFalse(levels.shot_line_clear(self.level, 7.5, 2.5, 10.5, 2.5))
        self.assertTrue(levels.shot_line_clear(self.level, 7.5, 2.5, 10.5, 2.5, .8, .8))
        self.assertTrue(levels.shot_line_clear(self.level, 7.5, 4.5, 10.5, 4.5))
        self.assertFalse(levels.shot_line_clear(self.level, 7.5, 4.5, 10.5, 4.5, .25, .25))

    def test_cover_support(self):
        self.assertEqual(levels.support_height(self.level, 8.5, 4.5, .18), .36)
        self.assertFalse(levels.traversal_clear(self.level, 7.5, 4.5, 0, 8.5, 4.5, 0))
        self.assertTrue(levels.traversal_clear(self.level, 7.5, 4.5, .36, 8.5, 4.5, .36))
