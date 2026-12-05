import unittest
from solitaireplus.games.silver_spring_rpg import map_view

class MapViewTests(unittest.TestCase):
    def test_scaled_offset(self):
        self.assertEqual(map_view.marker_points({'A':(50,100)}, (100,200), (10,20,200,400),(0,40)), {'A':(110,260)})
    def test_nearest(self):
        self.assertEqual(map_view.hit({'A':(10,10),'B':(25,10)}, (24,10)), 'B')
    def test_outside(self):
        self.assertIsNone(map_view.hit({'A':(0,0)}, (100,100)))
        self.assertIsNone(map_view.hit({}, (0,0)))
