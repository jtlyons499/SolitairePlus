import random
import unittest
from solitaireplus.games.dead_mans_hand.bot_combat import BotCombat
from solitaireplus.games.dead_mans_hand.bot_tactics import BotTactics
from solitaireplus.games.dead_mans_hand import bot_navigation

class TacticsTests(unittest.TestCase):
    def setUp(self):
        self.level = {"map": ("1111111111", "1........1", "1........1", "1........1", "1........1", "1111111111")}
        self.pose = dict(x=3.5,y=2.5,z=0.,angle=0.,pitch=0.)
        self.row = dict(pose=self.pose,health=100,team="none",protected_until=0.)
        self.enemy = dict(self.row,pose=dict(self.pose,x=6.5))
        self.combat = BotCombat(weapon="pistol",ammo=12)
        self.tactics = BotTactics()
        self.rng = random.Random(4)
    def observe(self, now, visible):
        self.combat.aim(self.level,1,self.row,{1:self.row,2:self.enemy},self.pose,now,.1,lambda *a:visible)
    def choose(self, now):
        return self.tactics.choose(self.level,self.row,self.combat,now,.18,self.rng,lambda *a:False)[0]
    def test_memory_not_hidden_position(self):
        self.observe(1,True)
        self.enemy["pose"] = dict(self.pose,x=7.5)
        self.observe(2,False)
        self.assertEqual(self.choose(2),(6.5,2.5,0.))
        self.assertIsNone(self.choose(6))
    def test_strafe(self):
        self.observe(1,True)
        goal=self.choose(1)
        self.assertAlmostEqual(goal[0],3.5)
        self.assertNotEqual(goal[1],2.5)
    def test_retreat(self):
        self.observe(1,True)
        self.row["health"]=25
        self.assertLess(self.choose(1)[0],3.5)
    def test_reload_without_target(self):
        self.combat.ammo=0
        self.combat.reload_at=2.
        self.combat.finish_reload(3.)
        self.assertEqual(self.combat.ammo,12)
        self.assertEqual(self.combat.reload_at,0.)
    def test_direct_goal(self):
        self.assertEqual(bot_navigation.patrol_route(self.level,(3.5,2.5),0.,.18,self.rng,goal=(4.2,2.5)),[(4.2,2.5)])
