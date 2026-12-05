import unittest
from unittest.mock import patch
from solitaireplus.games.dead_mans_hand import enemy_navigation as nav


class NavigationCacheTests(unittest.TestCase):
    def setUp(self):
        self.level = {"map": ("1111111", "1.....1", "1..1..1", "1.....1", "1111111")}
        self.cache = nav.NavigationCache()
        self.cache.prepare(self.level)
        self.a, self.b = (1.25,1.25,0.), (1.75,1.25,0.)

    def edge(self, a=None, b=None, speed=1.2, radius=.22, impulse=3.35, gravity=8.6):
        return self.cache.edge(self.level,a or self.a,b or self.b,speed,radius,impulse,gravity)

    def test_success_and_failure_cached(self):
        with patch.object(nav, "simulate", side_effect=[[self.a,self.b],None]) as sim:
            self.assertEqual(self.edge(), (self.a,self.b))
            self.assertEqual(self.edge(), (self.a,self.b))
            self.assertIsNone(self.edge(self.b,self.a))
            self.assertIsNone(self.edge(self.b,self.a))
            self.assertEqual(sim.call_count,2)

    def test_exact_physics_and_direction(self):
        with patch.object(nav,"simulate",return_value=None) as sim:
            self.edge(); self.edge(speed=1.3); self.edge(radius=.23)
            self.edge(impulse=3.4); self.edge(gravity=9.); self.edge(self.b,self.a)
            self.edge(b=(1.75,1.25,1.12))
            self.assertEqual(sim.call_count,7)

    def test_map_change_invalidates(self):
        with patch.object(nav,"simulate",return_value=None) as sim:
            self.edge(); self.cache.surface(self.level,1.25,1.25,.22)
            self.cache.prepare(dict(self.level))
            self.edge(); self.assertEqual(sim.call_count,1)
            self.level = {"map": ("111", "1.1", "111")}
            self.cache.prepare(self.level)
            self.assertFalse(self.cache.heights)
            self.edge(); self.assertEqual(sim.call_count,2)

    def test_lru_bound(self):
        self.cache.edge_limit=1
        with patch.object(nav,"simulate",return_value=None) as sim:
            self.edge(); self.edge(speed=2.); self.edge()
            self.assertEqual(sim.call_count,3)
            self.assertEqual(len(self.cache.edges),1)

    def test_off_grid_not_cached(self):
        with patch.object(nav,"simulate",return_value=None) as sim:
            self.edge(a=(1.26,1.25,0.)); self.edge(a=(1.26,1.25,0.))
            self.assertEqual(sim.call_count,2)
            self.assertFalse(self.cache.edges)

    def test_surface_cache(self):
        with patch.object(nav,"surfaces",return_value=[0.,1.12]) as fn:
            self.assertEqual(self.cache.surface(self.level,1.25,1.25,.22),(0.,1.12))
            self.cache.surface(self.level,1.25,1.25,.22)
            self.cache.surface(self.level,1.25,1.25,.23)
            self.assertEqual(fn.call_count,2)

    def test_route_equivalence(self):
        args=(self.level,(2.5,2.5,0.),(4.5,2.5,0.),1.2,.22,3.35,8.6,.7)
        expected=nav.route(*args)
        self.assertTrue(expected)
        self.assertEqual(nav.route(*args,cache=self.cache),expected)
        with patch.object(nav,"simulate",wraps=nav.simulate) as sim:
            actual=nav.route(*args,cache=self.cache)
            self.assertEqual(actual,expected)
            warm=sim.call_count
        with patch.object(nav,"simulate",wraps=nav.simulate) as sim:
            nav.route(*args)
            self.assertLess(warm,sim.call_count)
