import unittest
from solitaireplus.games.dead_mans_hand import levels, pvp

class ElevationTests(unittest.TestCase):
    def setUp(self):
        self.level={"map":("111111", "1.64.1", "1.5..1", "111111")}

    def test_ramp(self):
        self.assertAlmostEqual(levels.floor_height(self.level,2.5,1.5),.18)
        self.assertEqual(levels.floor_height(self.level,3.5,1.5),.36)
        self.assertAlmostEqual(levels.support_height(self.level,2.5,1.5,.2),.252)

    def test_platform_landing(self):
        self.assertEqual(levels.advance_elevation(.4,-1,.36,.05,8.6),(.36,0.0))

    def test_fall(self):
        z,v=levels.advance_elevation(.36,0,0,.05,8.6)
        self.assertLess(z,.36)
        self.assertLess(v,0)

    def test_traversal(self):
        clear=levels.traversal_clear
        self.assertTrue(clear(self.level,2.1,1.5,.036,2.9,1.5,.324))
        self.assertFalse(clear(self.level,1.5,2.5,0,3.5,2.5,0))
        self.assertTrue(clear(self.level,1.5,2.5,.7,3.5,2.5,.7))

    def test_network_pose(self):
        pose={"x":3.5,"y":1.5,"z":.36,"angle":0,"weapon":"pistol"}
        self.assertIsNotNone(pvp._pose_fields(pose,self.level))
        self.assertIsNone(pvp._pose_fields(dict(pose,z=0),self.level))

    def test_maps(self):
        self.assertEqual(levels.validate_levels(),[])
        self.assertTrue(any("6" in row for row in levels.LEVELS[5]["map"]))
