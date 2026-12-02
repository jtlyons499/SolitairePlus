import math
import unittest
from types import SimpleNamespace
from solitaireplus.games.dead_mans_hand import levels, game, pvp

class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.level={"map":("111111", "1.77.1", "1.5..1", "111111")}

    def test_two_layers(self):
        self.assertEqual(levels.floor_height(self.level,2.5,1.5,0),0)
        self.assertEqual(levels.floor_height(self.level,2.5,1.5,1.2),levels.BRIDGE_TOP)
        self.assertEqual(levels.support_height(self.level,2.5,1.5,.2,1.2),levels.BRIDGE_TOP)

    def test_headroom(self):
        self.assertTrue(levels.bridge_body_clear(self.level,2.5,1.5,0))
        self.assertFalse(levels.bridge_body_clear(self.level,2.5,1.5,.5))
        self.assertTrue(levels.bridge_body_clear(self.level,2.5,1.5,levels.BRIDGE_TOP))
        self.assertAlmostEqual(levels.bridge_ceiling(self.level,2.5,1.5,0),.24)
        self.assertTrue(math.isinf(levels.bridge_ceiling(self.level,2.5,1.5,1.2)))

    def test_traversal(self):
        clear=levels.traversal_clear
        self.assertTrue(clear(self.level,1.5,1.5,0,4.5,1.5,0))
        self.assertTrue(clear(self.level,2.5,1.5,1.12,3.5,1.5,1.12))
        self.assertFalse(clear(self.level,2.5,1.5,0,2.5,1.5,1.12))
        self.assertFalse(clear(self.level,1.5,1.5,.5,3.5,1.5,.5))

    def test_shots(self):
        clear=levels.shot_line_clear
        self.assertTrue(clear(self.level,1.5,1.5,4.5,1.5,.5,.5))
        self.assertTrue(clear(self.level,1.5,1.5,4.5,1.5,1.62,1.62))
        self.assertFalse(clear(self.level,1.5,1.5,4.5,1.5,.5,1.62))
        self.assertFalse(clear(self.level,2.5,1.5,2.5,1.5,.5,1.62))
        self.assertFalse(clear(self.level,1.5,1.5,2.,1.5,1.,1.))

    def test_pose(self):
        pose={"x":2.5,"y":1.5,"z":0,"angle":0,"weapon":"pistol","pitch":0}
        self.assertIsNotNone(pvp._pose_fields(pose,self.level))
        self.assertIsNone(pvp._pose_fields(dict(pose,z=.5),self.level))
        self.assertAlmostEqual(pvp._pose_fields(dict(pose,z=1.12),self.level)["z"],1.12)
        self.assertGreater(pvp._pose_fields(dict(pose,z=1.7),self.level)["z"],1.6)

    def test_ray_continues_under_deck(self):
        g=SimpleNamespace(level=self.level,player_x=1.5,player_y=1.5)
        hits=[]
        ray=game.DeadMansHandGame._cast_ray(g,0,hits)
        self.assertEqual(ray[1],"1")
        self.assertEqual([h[2] for h in hits],["7","7"])

    def test_maps(self):
        self.assertEqual(levels.validate_levels(),[])
        self.assertTrue(any("7" in row for row in levels.LEVELS[5]["map"]))
        self.assertEqual(levels.arena_extra_height({"map":("111","1.1","111")}),0)
        self.assertEqual(levels.arena_extra_height(self.level),levels.BRIDGE_TOP)
