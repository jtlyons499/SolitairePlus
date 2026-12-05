import unittest
from types import SimpleNamespace
from unittest.mock import patch
from solitaireplus.games.dead_mans_hand import game


class BridgeProjectionTests(unittest.TestCase):
    def compare(self, z, depth, end, horizon, zoom, side):
        # Reference: pre-9.1C.2 band endpoints and paint order.
        eye = .5 + z
        base = game.WALL_COLORS["3"]
        shade = max(.24, min(1., 1.08-depth/16)) * (.82 if side else 1.)
        face = tuple(min(255, int(c*shade)) for c in base)
        cap = tuple(min(255, int(c*shade*(1.25 if eye>game.BRIDGE_TOP else .60))) for c in base)
        expected, expected_covers = [], []
        def project(height, d):
            return horizon + game.vertical_projection_offset(eye-height,d,zoom)
        def paint(a,b,d,color):
            lo,hi=max(0,min(a,b)),min(game.RENDER_HEIGHT,max(a,b))
            if hi>lo:
                expected.append((color,(12,lo,1,hi-lo)))
                expected_covers.append((d,lo,hi))
        outside = eye>game.BRIDGE_TOP or eye<game.BRIDGE_BOTTOM
        if outside:
            plane=game.BRIDGE_TOP if eye>game.BRIDGE_TOP else game.BRIDGE_BOTTOM
            for i in range(7,-1,-1):
                a=depth+(end-depth)*i/8
                b=depth+(end-depth)*(i+1)/8
                paint(project(plane,a),project(plane,b),a,cap)
        paint(project(game.BRIDGE_TOP,depth),project(game.BRIDGE_BOTTOM,depth)+1,depth,face)
        actual, covers = [], []
        surface=SimpleNamespace(fill=lambda color,rect: actual.append((color,rect)))
        obj=SimpleNamespace(player_z=z,level={})
        with patch.object(game,"vertical_projection_offset",wraps=game.vertical_projection_offset) as proj:
            game.DeadMansHandGame._render_bridge_column(obj,surface,12,depth,end,horizon,zoom,side,covers)
            self.assertLessEqual(proj.call_count,10 if outside else 2)
        def pixels(fills):
            result = [None] * game.RENDER_HEIGHT
            for color, (x,y,w,h) in fills:
                self.assertEqual((x,w),(12,1))
                result[y:y+h] = [color]*h
            return result
        self.assertEqual(pixels(actual),pixels(expected))
        self.assertEqual(covers,expected_covers)
        self.assertLessEqual(len(actual),2 if outside else 1)
        self.assertLessEqual(len(actual),len(expected))

    def test_under_bridge(self):
        self.compare(0,.8,5.3,game.RENDER_HEIGHT//2,1.,0)

    def test_above_bridge(self):
        self.compare(game.BRIDGE_TOP, .055, 4.2,game.RENDER_HEIGHT//2,1.,1)

    def test_inside_slab_eye(self):
        self.compare((game.BRIDGE_TOP+game.BRIDGE_BOTTOM)/2-.5,1.,3.,100,1.,0)

    def test_pitch_zoom_and_clipping(self):
        for horizon in (-100, 200, 500):
            for zoom in (.8, 1.5, 2.1):
                self.compare(0,.055,7.7,horizon,zoom,1)

    def test_zero_length_interval(self):
        self.compare(0,1.5,1.5,game.RENDER_HEIGHT//2,1.,0)

    def test_horizontal_paint_union_and_offscreen_rejection(self):
        for z in (0., game.BRIDGE_TOP):
            for depth,end in ((.055,9.),(.5,3.),(2.,2.),(4.,8.)):
                for horizon in (-2000,-50,0,100,game.RENDER_HEIGHT,2000):
                    for zoom in (.5,1.,2.):
                        self.compare(z,depth,end,horizon,zoom,0)

    def test_randomized_pixel_and_occlusion_equivalence(self):
        import random
        rng=random.Random(913)
        for _ in range(500):
            near=rng.uniform(.055,12.)
            self.compare(rng.uniform(0,2.),near,near+rng.uniform(0,10),
                         rng.randrange(-500,700),rng.uniform(.3,3.),rng.randrange(2))

    def test_projection_fast_path_boundaries(self):
        import math
        for d in (0.0, .01, .055, math.nextafter(.055, 0.),
                  math.nextafter(.055, 1.), .25, 1., 12.):
            for z in (0., game.BRIDGE_BOTTOM-.5, game.BRIDGE_TOP-.5, 1.12):
                for zoom in (.3, 1., 3.):
                    self.compare(z,d,d+3.,100,zoom,1)
