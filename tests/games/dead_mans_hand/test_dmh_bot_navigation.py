import math
import random
import unittest
from solitaireplus.games.dead_mans_hand import bot_navigation as nav
from solitaireplus.games.dead_mans_hand.room_bots import RoomBot


class BotNavigationTests(unittest.TestCase):
    def setUp(self):
        self.level = {"map": ("1111111","1..1..1","1..1..1","1.....1","1111111")}

    def test_routes_around_wall(self):
        route = nav.patrol_route(self.level,(1.5,1.5),0.,.24,random.Random(4))
        self.assertTrue(route)
        self.assertGreaterEqual(len(route),4)
        for a,b in zip([(1.5,1.5)]+route,route):
            self.assertTrue(nav.clear(self.level,a,b,0.,.24))

    def test_disconnected_regions(self):
        level = {"map": ("1111111","1..1..1","1..1..1","1111111")}
        route = nav.patrol_route(level,(1.5,1.5),0.,.24,random.Random(1))
        self.assertTrue(route)
        self.assertTrue(all(x<3 for x,y in route))

    def test_patrol_and_lifecycle(self):
        bot = RoomBot(2147483647)
        bot.rng.seed(4)
        bot.observe(1,{"generation":0,"health":100})
        pose = dict(x=1.5,y=1.5,z=0.,angle=0.)
        seen = set()
        for _ in range(1000):
            pose = bot.movement_pose(self.level,pose,.05,2.,.24)
            p = (pose["x"],pose["y"])
            self.assertTrue(nav.clear(self.level,p,p,0.,.24))
            seen.add((int(p[0]),int(p[1])))
        self.assertGreater(len(seen),4)
        bot.observe(1,{"generation":1,"health":100})
        self.assertFalse(bot.waypoints)
        self.assertIsNone(bot.previous_goal)

    def test_stall_discards_route(self):
        bot = RoomBot(2147483647)
        bot.observe(1,{"generation":0,"health":100})
        bot.waypoints = [(2.5,1.5)]
        bot.progress_position = (1.5,1.5)
        bot.stalled = 1.99
        bot.movement_pose(self.level,dict(x=1.5,y=1.5,z=0.,angle=0.),.05,2.,.24)
        self.assertFalse(bot.waypoints)

    def test_no_height_transition(self):
        level = {"map": ("11111","1.4.1","11111")}
        self.assertEqual(nav.patrol_route(level,(1.5,1.5),0.,.24,random.Random(0)),[])
