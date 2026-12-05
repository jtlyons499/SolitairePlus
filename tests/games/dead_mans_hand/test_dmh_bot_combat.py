import random
import unittest
from solitaireplus.games.dead_mans_hand.bot_combat import BotCombat
from solitaireplus.games.dead_mans_hand.room_bots import RoomBot

class BotCombatTests(unittest.TestCase):
    def setUp(self):
        self.bot=BotCombat()
        self.rng=random.Random(1)
        self.pose=dict(x=1.5,y=1.5,z=0.,angle=0.,weapon="pistol")
        self.row=dict(pose=self.pose,team="red",health=100,protected_until=0.)
        self.enemy=dict(pose=dict(self.pose,x=3.5),team="blue",health=100,protected_until=0.)
    def aim(self,now,enemy=None,hits=lambda *a:True):
        return self.bot.aim({},1,self.row,{1:self.row,2:enemy or self.enemy},self.pose,now,.1,hits)
    def test_reaction(self):
        self.assertFalse(self.aim(1.)[1])
        self.assertTrue(self.aim(1.5)[1])
    def test_exclusions(self):
        for enemy in (dict(self.enemy,team="red"),dict(self.enemy,health=0),dict(self.enemy,protected_until=10.),dict(self.enemy,pose=dict(self.pose,x=.5))):
            self.assertFalse(self.aim(1.,enemy)[1]); self.assertIsNone(self.bot.target)
        self.aim(1.,hits=lambda *a:False); self.assertIsNone(self.bot.target)
    def test_weapon_reload(self):
        self.assertEqual(self.bot.equip("kar98k",self.rng),"kar98k")
        self.bot.ammo=1
        pose=dict(self.pose,weapon="kar98k")
        self.assertIsNotNone(self.bot.shot(pose,1.,self.rng))
        self.bot.fired(1.)
        self.assertIsNone(self.bot.shot(pose,2.,self.rng))
        self.assertIsNotNone(self.bot.shot(pose,5.,self.rng))
        self.assertEqual(self.bot.ammo,5)
    def test_cooldown(self):
        self.bot.equip("pistol",self.rng)
        self.bot.fired(1.)
        self.assertIsNone(self.bot.shot(self.pose,1.1,self.rng))
        self.assertIsNotNone(self.bot.shot(self.pose,1.3,self.rng))
    def test_life_reset(self):
        bot=RoomBot(123)
        bot.observe(1,{"generation":0,"health":100})
        bot.combat.equip("pistol",self.rng)
        bot.observe(1,{"generation":0,"health":100})
        self.assertEqual(bot.combat.ammo,12)
        bot.observe(1,{"generation":1,"health":100})
        self.assertEqual(bot.combat.weapon,"")
