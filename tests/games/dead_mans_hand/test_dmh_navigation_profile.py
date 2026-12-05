import unittest
from solitaireplus.games.dead_mans_hand import enemy_navigation as nav, performance


class NavigationProfileTests(unittest.TestCase):
    def setUp(self):
        self.perf = performance.Performance()
        self.perf.toggle()

    def test_zero_frames_included(self):
        self.perf.begin_enemy_sample(4)
        self.perf.increment("nav requests", 2)
        self.perf.begin_draw((0, "clear"))
        self.perf.finish_draw()
        self.perf.begin_enemy_sample(4)
        self.perf.begin_draw((0, "clear"))
        self.perf.finish_draw()
        self.assertEqual(self.perf.average("nav requests"), 1)
        self.assertEqual(self.perf.average("nav searches"), 0)

    def test_disabled_never_reads_clock(self):
        def forbidden():
            raise AssertionError("clock used while disabled")
        perf = performance.Performance(clock=forbidden)
        perf.begin_enemy_sample(4)
        perf.increment("nav requests")
        self.assertEqual(perf.timed_call("nav route", lambda: 7), 7)
        self.assertEqual(perf.pending, {})

    def test_timing_preserves_return(self):
        stamps = iter((1.0, 1.005))
        self.perf.clock = lambda: next(stamps)
        self.assertEqual(self.perf.timed_call("nav simulate", lambda: [1, 2]), [1, 2])
        self.assertAlmostEqual(self.perf.pending["nav simulate"], 5)

    def test_direct_route_unchanged(self):
        level = {"map": ("1111111", "1.....1", "1.....1", "1111111")}
        args = (level, (1.5, 1.5, 0), (4.5, 1.5, 0), 1.2, .22, 3.35, 8.6, .7)
        expected = nav.route(*args)
        self.assertTrue(expected)
        self.assertEqual(nav.route(*args, profile=self.perf), expected)
        self.assertGreater(self.perf.pending["nav edges"], 0)
        self.assertEqual(self.perf.pending.get("nav searches", 0), 0)

    def test_astar_route_unchanged(self):
        level = {"map": ("1111111", "1.....1", "1..1..1", "1.....1", "1111111")}
        args = (level, (2.5, 2.5, 0), (4.5, 2.5, 0), 1.2, .22, 3.35, 8.6, .7)
        expected = nav.route(*args)
        self.assertTrue(expected)
        self.assertEqual(nav.route(*args, profile=self.perf), expected)
        self.assertEqual(self.perf.pending["nav searches"], 1)
        self.assertGreater(self.perf.pending["nav nodes"], 0)
