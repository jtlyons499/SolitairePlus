import random
import unittest
from solitaireplus.games.dead_mans_hand import respawn_selection as sp, levels

class RespawnTests(unittest.TestCase):
    def setUp(self):
        self.level={"map":("111111111111", "1..........1", "1..........1", "1..........1", "111111111111"),"player":(1.5,1.5,0.)}
    def row(self,x,y,team="none",hp=100):
        return dict(pose=dict(x=x,y=y,z=0.),team=team,health=hp)
    def choose(self,row,players,seed=1):
        return sp.select_spawn(self.level,row,players,.24,random.Random(seed))
    def test_ffa_distance_and_previous(self):
        row=self.row(9.5,2.5,hp=0); row["last_spawn"]=(10.5,2.5)
        p=self.choose(row,{0:row,1:self.row(1.5,2.5)})
        self.assertGreaterEqual(p[0],8.5)
        self.assertNotEqual(p[:2],row["last_spawn"])
    def test_team_grouping(self):
        row=self.row(1.5,1.5,"red",0)
        ally=self.row(5.5,2.5,"red")
        p=self.choose(row,{0:row,1:ally})
        self.assertLessEqual(__import__('math').dist(p[:2],(5.5,2.5)),5.)
    def test_random_variation_and_occupancy(self):
        row=self.row(1.5,1.5,hp=0); ally=self.row(2.5,2.5)
        points={self.choose(row,{0:row,1:ally},i)[:2] for i in range(20)}
        self.assertGreater(len(points),1)
        self.assertNotIn((2.5,2.5),points)
    def test_dead_players_ignored(self):
        row=self.row(1.5,1.5,hp=0)
        self.assertEqual(self.choose(row,{0:row}),self.choose(row,{0:row,1:self.row(7.5,2.5,hp=0)}))
    def test_all_authored_arenas(self):
        for level in levels.LEVELS:
            with self.subTest(level=level.get("name")):
                row=self.row(*level["player"][:2],hp=0)
                p=sp.select_spawn(level,row,{0:row},.24,random.Random(1))
                self.assertIsNotNone(p)
                self.assertEqual(levels.support_height(level,*p[:2],.24,0.),0.)
                self.assertTrue(levels.bridge_body_clear(level,*p[:2],0.,.24))
