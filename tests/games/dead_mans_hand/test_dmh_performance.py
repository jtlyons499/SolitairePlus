import unittest
from types import SimpleNamespace
from solitaireplus.games.dead_mans_hand import performance


class DMHPerformanceTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.perf = performance.Performance(lambda: self.now)

    def test_disabled_does_not_read_clock(self):
        def forbidden():
            raise AssertionError("disabled profiler read clock")
        p = performance.Performance(forbidden)
        p.begin_draw(); p.mark("world"); p.geometry_hit("7"); p.finish_draw()
        p.overlay(None, None)
        self.assertFalse(p.samples)

    def test_stage_and_frame_interval(self):
        p = self.perf; p.toggle(); p.begin_draw("arena")
        self.now = .01; p.mark("world")
        self.now = .015; p.mark("sprites"); p.finish_draw()
        self.now = .02; p.begin_draw("arena")
        self.now = .03; p.mark("world"); p.finish_draw()
        self.assertAlmostEqual(p.average("world"), 10)
        self.assertAlmostEqual(p.average("frame"), 20)
        self.assertIn("FPS 50.0", p.lines()[0])

    def test_geometry_counts_reset_and_toggle_clears(self):
        p = self.perf; p.toggle(); p.begin_draw()
        p.geometry_hit("7"); p.geometry_hit("7"); p.geometry_hit("6"); p.geometry_hit("1")
        p.finish_draw()
        self.assertEqual(p.samples[-1]["bridge hits"], 2)
        self.assertEqual(p.samples[-1]["ramp hits"], 1)
        p.begin_draw(); self.assertEqual(p.counts["bridge hits"], 0)
        p.toggle(); self.assertFalse(p.samples); self.assertFalse(p.enabled)

    def test_update_return_and_inclusive_room_timing(self):
        p = self.perf; p.toggle()
        obj = SimpleNamespace(performance=p)
        @performance.measure_update
        def update(game):
            self.now += .004
            return 17
        @performance.measure_room
        def room(mode):
            result = update(mode.game)
            self.now += .002
            return result
        self.assertEqual(room(SimpleNamespace(game=obj)), 17)
        p.begin_draw(); p.finish_draw()
        self.assertAlmostEqual(p.average("update"), 4)
        self.assertAlmostEqual(p.average("room"), 6)

    def test_level_change_resets_samples(self):
        p = self.perf; p.toggle(); p.begin_draw(1); p.finish_draw()
        p.begin_draw(2); self.assertFalse(p.samples)
        self.assertIsNone(p.average("frame"))

    def test_long_gap_does_not_pollute_fps(self):
        p = self.perf; p.toggle(); p.begin_draw(); p.finish_draw()
        self.now = 2; p.begin_draw(); p.finish_draw()
        self.assertIsNone(p.average("frame"))
