import unittest
from solitaireplus.games.dead_mans_hand import pvp


class PolishTests(unittest.TestCase):
    def test_spectator_selection(self):
        remotes={3:{"pose":{"dead":False,"team":"red"}},1:{"pose":{"dead":False,"team":"blue"}},2:{"pose":{"dead":True,"team":"red"}},4:{"pose":{"dead":False,"team":"red"}}}
        self.assertEqual(pvp.dmh_spectator_ids(remotes,"red"),[3,4])
        self.assertEqual(pvp.dmh_spectator_ids(remotes,"none"),[1,3,4])
        self.assertEqual(pvp.dmh_spectator_next([3,4],3,-1),4)
        self.assertEqual(pvp.dmh_spectator_next([3,4],4,1),3)
        self.assertEqual(pvp.dmh_spectator_next([3,4],2),3)
        self.assertIsNone(pvp.dmh_spectator_next([],3))

    def test_interpolation_frame_rate(self):
        for n in (30,60,144):
            blend=pvp.dmh_blend(8,1/n)
            self.assertAlmostEqual((1-blend)**n,1-pvp.dmh_blend(8,1),places=10)
        self.assertEqual(pvp.dmh_blend(8,-1),0)
