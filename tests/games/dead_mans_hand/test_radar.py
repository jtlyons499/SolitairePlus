import unittest
import math
from solitaireplus.games.dead_mans_hand import radar


class RadarTests(unittest.TestCase):
    def row(self, x=2, y=3, team="red", generation=0, dead=False, shot=None):
        return dict(x=x,y=y,team=team,generation=generation,dead=dead,radar_shot=shot)

    def test_snapshot_expiry_generation_and_validation(self):
        row=dict(health=100,generation=2,radar_shot=(2,3,10.,2,5))
        self.assertEqual(radar.snapshot_shot(row,11.),[2,3,1.,5])
        self.assertIsNone(radar.snapshot_shot(row,13.))
        row["generation"]=3
        self.assertIsNone(radar.snapshot_shot(row,11.))
        for bad in ([True,3,0,1],[2,3,float("nan"),1],[2,3,3,1],[2,3,0,False],[99,3,0,1]):
            self.assertIsNone(radar.clean_shot(bad,(20,20)))

    def test_enemy_position_stays_at_shot_and_repeated_snapshot_does_not_extend(self):
        state=radar.RadarState()
        row=self.row(9,8,shot=(2,3,0.,1))
        state.update({1:row},0,10.)
        row["x"]=11
        state.update({1:row},0,11.)
        remote={1:{"target":row}}
        self.assertEqual(list(state.markers(remote,"none",12.))[0][:3],(2,3,"enemy"))
        self.assertEqual(list(state.markers(remote,"none",13.)),[])

    def test_team_and_ffa_and_respawn(self):
        state=radar.RadarState(); row=self.row(shot=(2,3,0.,1))
        state.update({1:row},0,10.); remote={1:{"target":row}}
        self.assertEqual(list(state.markers(remote,"red",10.))[0][2],"ally")
        self.assertEqual(list(state.markers(remote,"none",10.))[0][2],"enemy")
        row.update(dead=True); state.update({1:row},0,10.5)
        self.assertEqual(list(state.markers(remote,"red",10.5)),[])
        row.update(dead=False,generation=1,radar_shot=None); state.update({1:row},0,11.)
        self.assertEqual(list(state.markers(remote,"none",11.)),[])

    def test_projection(self):
        self.assertEqual(radar.project(16,0,0,80),(0,-80))
        self.assertEqual(radar.project(0,16,0,80),(80,0))
        self.assertEqual(radar.project(0,16,math.pi/2,80),(0,-80))
        self.assertEqual(radar.project(160,0,0,80),(0,-80))

if __name__ == '__main__': unittest.main()
