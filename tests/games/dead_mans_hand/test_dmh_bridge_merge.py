import unittest
from types import SimpleNamespace
from solitaireplus.games.dead_mans_hand import game


class BridgeMergeTests(unittest.TestCase):
    def test_contiguous_bridge_keeps_entry_side_and_extent(self):
        hits = [(0.5, 1.5, "7", 0), (1.5, 2.5, "7", 1),
                (2.5, 3.5, "7", 0)]
        self.assertEqual(game.merge_bridge_hits(hits), [(0.5, 3.5, "7", 0)])
        self.assertEqual(len(hits), 3)

    def test_separate_runs_do_not_merge_across_air(self):
        hits = [(0.5, 1.5, "7", 0), (2.5, 3.5, "7", 1)]
        self.assertEqual(game.merge_bridge_hits(hits), hits)

    def test_ramp_and_other_cover_preserved(self):
        hits = [(0, 1, "7", 0), (1, 2, "6", 0), (2, 3, "7", 0),
                (3, 4, "5", 1), (4, 5, "7", 1)]
        self.assertEqual(game.merge_bridge_hits(hits), hits)

    def test_start_inside_bridge_and_zero_length_corner(self):
        hits = [(0, .5, "7", 0), (.5, .5, "7", 1), (.5, 1.5, "7", 0)]
        self.assertEqual(game.merge_bridge_hits(hits), [(0, 1.5, "7", 0)])

    def test_empty_and_single_hit(self):
        self.assertEqual(game.merge_bridge_hits([]), [])
        for tile in ("5", "6", "7"):
            hits = [(1, 2, tile, 0)]
            self.assertEqual(game.merge_bridge_hits(hits), hits)

    def test_real_dda_keeps_raw_hits_and_merges_render_run(self):
        obj = SimpleNamespace(level={"map": ("111111", "1.77.1", "111111")},
                              player_x=1.5, player_y=1.5)
        hits = []
        ray = game.DeadMansHandGame._cast_ray(obj, 0, hits)
        self.assertEqual(ray[1], "1")
        self.assertEqual(hits, [(0.5, 1.5, "7", 0), (1.5, 2.5, "7", 0)])
        self.assertEqual(game.merge_bridge_hits(hits), [(0.5, 2.5, "7", 0)])
