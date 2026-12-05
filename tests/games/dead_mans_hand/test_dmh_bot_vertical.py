import math
import random
import unittest
from solitaireplus.games.dead_mans_hand import bot_vertical as v, levels
from solitaireplus.games.dead_mans_hand.room_bots import RoomBot


def corridor(row):
    return {'map': ('1'*len(row),row,'1'*len(row))}


class BotVerticalTests(unittest.TestCase):
    def edge(self,row,a,b):
        level = corridor(row)
        path = v.checked_edge(level['map'],a,b,1.9125,.24,3.35,8.6)
        if path:
            self.assertLess(math.dist(path[-1],b),.001)
            for p,q in zip(path,path[1:]):
                self.assertTrue(v.segment_clear(level,p,q,.24))
        return path

    def test_jump_and_drop(self):
        a,b = (2.75,1.25,0.),(3.25,1.25,.36)
        path = self.edge('1..4..1',a,b)
        self.assertTrue(path)
        self.assertGreater(max(p[2] for p in path),.36)
        self.assertTrue(self.edge('1..4..1',b,a))

    def test_ramp(self):
        a,b = (2.75,1.25,0.),(3.25,1.25,.1764)
        path = self.edge('1..64..1',a,b)
        self.assertTrue(path)
        self.assertLessEqual(max(p[2] for p in path),.18)

    def test_bridge_layers_and_access(self):
        a,b = (5.25,1.25,0.),(5.75,1.25,0.)
        self.assertTrue(self.edge('1..457..1',a,b))
        self.assertTrue(self.edge('1..457..1',(4.75,1.25,.68),(5.25,1.25,1.12)))
        self.assertTrue(self.edge('1..457..1',(5.25,1.25,1.12),(5.75,1.25,1.12)))
        self.assertIsNone(self.edge('1..457..1',a,(5.75,1.25,1.12)))

    def test_full_wall_and_tall_step(self):
        self.assertIsNone(self.edge('1..1..1',(2.75,1.25,0.),(4.25,1.25,0.)))
        self.assertIsNone(self.edge('1..5..1',(2.75,1.25,0.),(3.25,1.25,.68)))

    def test_patrol_reaches_bridge_and_lands(self):
        level = corridor('1..457..1')
        bot = RoomBot(2147483647)
        bot.rng.seed(4)
        bot.observe(1,{'generation':0,'health':100})
        pose = dict(x=1.5,y=1.5,z=0.,angle=0.)
        deck = landed = False
        for i in range(4000):
            dt = (.016,.033,.05,.1)[i%4]
            result = bot.movement_pose(level,pose,dt,1.9125,.24)
            a,b = (tuple(p[k] for k in 'xyz') for p in (pose,result))
            self.assertTrue(v.segment_clear(level,a,b,.24))
            self.assertLessEqual(math.dist(a[:2],b[:2]),1.9125*dt+.00001)
            pose = result
            if 5.24<=b[0]<=5.76 and abs(b[2]-1.12)<.001:
                deck = True
            if deck and b[2]<.001:
                landed = True
                break
        self.assertTrue(deck)
        self.assertTrue(landed)
        bot.observe(1,{'generation':1,'health':100})
        self.assertFalse(bot.vertical.samples)
        self.assertIsNone(bot.vertical.expected)

    def test_rejected_pose_recovers(self):
        level = corridor('1..4..1')
        ctrl = v.VerticalPatrol()
        pose = dict(x=2.75,y=1.25,z=0.,angle=0.)
        ctrl.samples.extend([(2.75,1.25,.1)])
        q = ctrl.step(level,pose,.04,1.9125,.24,random.Random(1),3.35,8.6)
        self.assertGreater(q['z'],0.)
        q = ctrl.step(level,pose,.04,1.9125,.24,random.Random(1),3.35,8.6)
        self.assertEqual(q,pose)
        self.assertFalse(ctrl.samples)

    def test_airborne_recovery_lands(self):
        level = corridor('1..4..1')
        ctrl = v.VerticalPatrol(delay=10.)
        pose = dict(x=2.5,y=1.25,z=.4,angle=0.)
        for _ in range(30):
            pose = ctrl.step(level,pose,.04,1.9125,.24,random.Random(1),3.35,8.6)
        self.assertEqual(pose['z'],0.)
