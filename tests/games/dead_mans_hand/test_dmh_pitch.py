import math
import unittest
from solitaireplus.games.dead_mans_hand import levels, pvp

class PitchTests(unittest.TestCase):
    def setUp(self):
        self.level={"map":("111111", "1..4.1", "1.5..1", "111111")}

    def test_projection(self):
        flat=pvp.remote_projection(3,0,levels.FOV)
        up=pvp.remote_projection(3,0,levels.FOV,pitch=.2)
        down=pvp.remote_projection(3,0,levels.FOV,pitch=-.2)
        self.assertGreater(up[-1],flat[-1])
        self.assertLess(down[-1],flat[-1])
        self.assertEqual(up[:4],flat[:4])

    def test_upward_shot(self):
        shooter={"x":1.5,"y":1.5,"z":0,"angle":0,"pitch":0}
        target={"x":3.5,"y":1.5,"z":.68,"pitch":0}
        self.assertFalse(pvp._shot_hits(self.level,shooter,target))
        self.assertTrue(pvp._shot_hits(self.level,dict(shooter,pitch=math.atan(.5/2)),target))

    def test_downward_shot(self):
        shooter={"x":3.5,"y":1.5,"z":.68,"angle":math.pi,"pitch":0}
        target={"x":1.5,"y":1.5,"z":0,"pitch":0}
        self.assertFalse(pvp._shot_hits(self.level,shooter,target))
        self.assertTrue(pvp._shot_hits(self.level,dict(shooter,pitch=math.atan(-.68/2)),target))

    def test_cover_blocks_ray(self):
        shooter={"x":1.5,"y":2.5,"z":0,"angle":0,"pitch":0}
        target={"x":3.5,"y":2.5,"z":0,"pitch":0}
        self.assertFalse(pvp._shot_hits(self.level,shooter,target))

    def test_pitch_clamp_and_invalid(self):
        raw={"x":1.5,"y":1.5,"z":0,"angle":0,"weapon":"pistol","pitch":9}
        self.assertAlmostEqual(pvp._pose_fields(raw,self.level)["pitch"],math.pi/4)
        for bad in (float("nan"),float("inf"),True,"bad"):
            self.assertIsNone(pvp._pose_fields(dict(raw,pitch=bad),self.level))

    def test_ads_pitch_scale(self):
        self.assertGreater(levels.pitch_offset(.2,levels.FOV/2),levels.pitch_offset(.2,levels.FOV))
