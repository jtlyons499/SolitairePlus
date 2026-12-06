"""Partial cover projection and frame-local texture lookup regressions."""
import math
import random
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from solitaireplus.games.dead_mans_hand import game


class CoverProjectionTests(unittest.TestCase):
    def test_shared_scale_matches_original_projection(self):
        rng = random.Random(914)
        for _ in range(2000):
            depth = rng.uniform(0, 30)
            zoom = rng.uniform(.3, 3)
            eye = rng.uniform(.5, 3)
            h = rng.uniform(0, 1.2)
            scale = min(game.RENDER_HEIGHT * 3,
                        game.RENDER_HEIGHT * .92 * zoom / max(.055, depth))
            self.assertEqual(round(eye * scale), game.vertical_projection_offset(eye, depth, zoom))
            self.assertEqual(round((eye-h) * scale), game.vertical_projection_offset(eye-h, depth, zoom))

    def render(self, hits, textured=False):
        class Surface:
            def __init__(self): self.fills = []; self.blits = []
            def fill(self, color, rect): self.fills.append((color, rect))
            def blit(self, stripe, pos): self.blits.append(pos)
        surface = Surface()
        calls = []
        texture = SimpleNamespace(get_width=lambda: 16, get_height=lambda: 16,
                                  subsurface=lambda rect: object())
        def asset(name):
            calls.append(name)
            return texture if textured and name == 'wall_6.png' else None
        obj = SimpleNamespace(render_surface=surface, player_z=0., player_x=1.5,
            player_y=1.5, player_angle=0., ads_blend=0., level={},
            camera_horizon=lambda: game.RENDER_HEIGHT//2,
            _draw_environment_background=lambda *a: None,
            current_weapon_config=lambda: {'ads_fov': game.FOV},
            _cover_spans=[[] for _ in range(4)], _z_buffer=[0.]*4,
            _level_asset=asset)
        def cast(angle, result):
            result.extend(hits)
            return 8., '1', .1, 0, .5
        obj._cast_ray = cast
        perf = SimpleNamespace(enabled=False)
        with patch.object(game, 'RENDER_WIDTH', 4), patch.object(game.performance, 'for_game', return_value=perf),              patch.object(game.pygame.draw, 'line'), patch.object(game.pygame.transform, 'scale',
                 return_value=SimpleNamespace(fill=lambda *a, **k: None)):
            game.DeadMansHandGame._render_world(obj)
        return obj, surface, calls

    def test_missing_texture_lookup_once_per_frame(self):
        _, _, calls = self.render([(1., 2., '6', 0), (3., 4., '6', 1)])
        self.assertEqual(calls.count('wall_1.png'), 1)
        self.assertEqual(calls.count('wall_6.png'), 1)

    def test_textured_ramps_keep_rendering(self):
        obj, surface, calls = self.render([(1., 2., '6', 0)], textured=True)
        self.assertEqual(calls.count('wall_6.png'), 1)
        self.assertTrue(surface.blits)
        self.assertTrue(any(obj._cover_spans))

    def test_ramps_keep_individual_occlusion_spans(self):
        obj, _, _ = self.render([(1., 2., '6', 0), (3., 4., '6', 1)])
        self.assertTrue(all(len(spans) == 2 for spans in obj._cover_spans))
        self.assertTrue(all(spans[0][0] > spans[1][0] for spans in obj._cover_spans))

    def test_numeric_cover_equivalence(self):
        rng = random.Random(9122)
        # Solid wall roofline fills are drawn before partial cover. Capture
        # the wall-only background independently; keep exact cover assertions.
        _, wall_only, _ = self.render([])
        wall_fills = {column: [] for column in range(4)}
        for fill in wall_only.fills:
            wall_fills[fill[1][0]].append(fill)
        for _ in range(150):
            near = rng.uniform(.02, 12.)
            far = near + rng.uniform(0., 1.4)
            tile = rng.choice(("4", "5", "6"))
            side = rng.randrange(2)
            obj, surface, _ = self.render([(near, far, tile, side)])
            expected_spans = []
            expected_fills = []
            horizon = game.RENDER_HEIGHT//2
            eye = .5
            for column in range(4):
                expected_fills.extend(wall_fills[column])
                ray_angle = (column / 3 - .5)*game.FOV
                ray_cos = math.cos(ray_angle)
                depth = max(.055, near*ray_cos)
                end_depth = max(depth, far*ray_cos)
                h = far_h = game.COVER_HEIGHTS[tile]
                if tile == "6":
                    rx = math.cos(ray_angle)
                    cell_x = math.floor(1.5+rx*(near+far)*.5)
                    h = .36*max(0,min(1,1.5+rx*near-cell_x))
                    far_h = .36*max(0,min(1,1.5+rx*far-cell_x))
                bottom = horizon+game.vertical_projection_offset(eye,depth,1.)
                top = horizon+game.vertical_projection_offset(eye-h,depth,1.)
                far_top = horizon+game.vertical_projection_offset(eye-far_h,end_depth,1.)
                first = min(top,far_top) if eye > min(h,far_h) else top
                lo,hi = max(0,first),min(game.RENDER_HEIGHT,bottom+1)
                spans = []
                if lo < hi:
                    spans.append((depth,lo,hi))
                    base = game.WALL_COLORS[game.COVER_MATERIALS[tile]]
                    shade = max(.24,min(1.,1.08-depth/16))*(.82 if side else 1.)
                    face = tuple(min(255,int(c*shade)) for c in base)
                    cap = tuple(min(255,int(c*shade*1.25+12)) for c in base)
                    face_start = max(lo,top)
                    if face_start < hi:
                        expected_fills.append((face,(column,face_start,1,hi-face_start)))
                    if lo < min(hi,top):
                        expected_fills.append((cap,(column,lo,1,min(hi,top)-lo)))
                expected_spans.append(spans)
            self.assertEqual(obj._cover_spans, expected_spans)
            self.assertEqual(surface.fills, expected_fills)

