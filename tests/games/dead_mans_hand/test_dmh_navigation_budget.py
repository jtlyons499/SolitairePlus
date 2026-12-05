import unittest
from solitaireplus.games.dead_mans_hand.enemy_navigation import RouteBudget


class RouteBudgetTests(unittest.TestCase):
    def test_count_and_fifo(self):
        a,b,c = object(),object(),object()
        q = RouteBudget(max_routes=2)
        q.begin_frame()
        self.assertTrue(q.admit(a))
        self.assertTrue(q.admit(b))
        self.assertFalse(q.admit(c))
        q.begin_frame()
        self.assertFalse(q.admit(a))
        self.assertTrue(q.admit(c))
        self.assertTrue(q.admit(a))

    def test_soft_time_budget(self):
        stamps = iter((0., .010))
        q = RouteBudget(clock=lambda: next(stamps))
        a,b = object(),object()
        q.begin_frame()
        self.assertTrue(q.admit(a))
        self.assertEqual(q.run(lambda: 42),42)
        self.assertFalse(q.admit(b))
        q.begin_frame()
        self.assertTrue(q.admit(b))

    def test_stale_request_expires(self):
        q = RouteBudget(max_routes=1)
        a,b,c = object(),object(),object()
        q.begin_frame()
        self.assertTrue(q.admit(a))
        self.assertFalse(q.admit(b))
        q.begin_frame()
        self.assertFalse(q.admit(c))
        q.begin_frame()
        self.assertTrue(q.admit(c))

    def test_exception_still_charged(self):
        stamps=iter((0., .005))
        q=RouteBudget(clock=lambda: next(stamps))
        def fail():
            raise ValueError('test')
        with self.assertRaises(ValueError):
            q.run(fail)
        self.assertAlmostEqual(q.spent,.005)

    def test_new_level_budget_is_independent(self):
        a,b=object(),object()
        q=RouteBudget(max_routes=1)
        self.assertTrue(q.admit(a))
        self.assertFalse(q.admit(b))
        fresh=RouteBudget(max_routes=1)
        self.assertTrue(fresh.admit(a))
