import unittest
from types import SimpleNamespace
from solitaireplus.games.dead_mans_hand import levels, game, pvp

class CoverTests(unittest.TestCase):
    def setUp(self):
        self.level = {"map": ("11111", "1.4.1", "1.5.1", "1.1.1", "11111")}

    def test_solid_collision_and_height(self):
        self.assertEqual(levels.wall_at(self.level,2.5,1.5),"4")
        self.assertEqual(levels.height_at(self.level,2.5,1.5),.36)
        self.assertEqual(levels.height_at(self.level,2.5,2.5),.68)
        self.assertEqual(levels.height_at(self.level,1.5,1.5),0)

    def test_shots_over_cover(self):
        clear=levels.shot_line_clear
        self.assertTrue(clear(self.level,1.5,1.5,3.5,1.5))
        self.assertFalse(clear(self.level,1.5,2.5,3.5,2.5))
        self.assertTrue(clear(self.level,1.5,2.5,3.5,2.5,1.,1.))
        self.assertFalse(clear(self.level,1.5,3.5,3.5,3.5,2.,2.))

    def test_room_shot_rules(self):
        shooter = {"x": 1.5, "y": 2.5, "angle": 0, "z": 0}
        target = {"x": 3.9, "y": 2.5, "z": 0}
        self.assertFalse(pvp._shot_hits(self.level, shooter, target))
        self.assertTrue(pvp._shot_hits(self.level, dict(shooter, z=.6), target))

    def test_ray_continues_past_cover(self):
        g=SimpleNamespace(level=self.level,player_x=1.5,player_y=1.5)
        hits=[]
        result=game.DeadMansHandGame._cast_ray(g,0,hits)
        self.assertEqual(result[1],"1")
        self.assertEqual(hits[0][2],"4")
        self.assertAlmostEqual(hits[0][0],.5)
        self.assertAlmostEqual(result[0],2.5)

    def test_partial_occlusion(self):
        g=SimpleNamespace(_z_buffer=[10]*levels.RENDER_WIDTH,
            _cover_spans=[[(2,80,160)]]*levels.RENDER_WIDTH)
        clip=game.DeadMansHandGame.visible_column_spans
        self.assertEqual(clip(g,10,4,50,180),[(50,80),(160,180)])
        self.assertEqual(clip(g,10,1,50,180),[(50,180)])
        self.assertEqual(clip(g,10,12,50,180),[])

    def test_stock_maps_validate(self):
        self.assertEqual(levels.validate_levels(),[])
        self.assertTrue(any("4" in r for r in levels.LEVELS[5]["map"]))
