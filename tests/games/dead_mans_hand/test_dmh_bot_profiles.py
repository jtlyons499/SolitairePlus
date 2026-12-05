import unittest
import random
from solitaireplus.games.dead_mans_hand.bot_profiles import PROFILES, profile_for
from solitaireplus.games.dead_mans_hand.bot_combat import BotCombat
from solitaireplus.games.dead_mans_hand.room_bots import RoomBot

class DifficultyTests(unittest.TestCase):
    def test_ordering(self):
        e,m,h = (PROFILES[k] for k in ("easy","medium","hard"))
        self.assertGreater(e.reaction,m.reaction)
        self.assertGreater(m.reaction,h.reaction)
        self.assertGreater(e.aim_error,h.aim_error)
        self.assertLess(e.memory,h.memory)
        self.assertLess(e.detection_range,h.detection_range)
    def test_reaction_in_controller(self):
        pose=dict(x=1.5,y=1.5,z=0.,angle=0.,pitch=0.)
        row=dict(pose=pose,health=100,team="red",protected_until=0.)
        enemy=dict(row,team="blue",pose=dict(pose,x=3.5))
        for difficulty, expected in (("easy",False),("medium",False),("hard",True)):
            bot=BotCombat(profile=PROFILES[difficulty])
            args=({},1,row,{1:row,2:enemy},pose)
            self.assertFalse(bot.aim(*args,1.,.1,lambda *a:True)[1])
            self.assertEqual(bot.aim(*args,1.3,.1,lambda *a:True)[1],expected)
    def test_personality(self):
        a=profile_for("medium","aggressive")
        c=profile_for("medium","cautious")
        self.assertLess(a.retreat_health,c.retreat_health)
        self.assertLess(a.range_scale,c.range_scale)
        self.assertEqual(a.aim_error,c.aim_error)
    def test_lifecycle(self):
        bot=RoomBot(123,"hard",personality="marksman")
        bot.observe(1,dict(generation=0,health=100))
        bot.reset()
        self.assertEqual(bot.personality,"marksman")
        self.assertEqual(bot.combat.profile,profile_for("hard","marksman"))
        bot.difficulty="easy"
        bot.refresh_profile()
        bot.observe(2,dict(generation=1,health=100))
        self.assertEqual(bot.combat.profile,profile_for("easy","marksman"))
    def test_weapon_cooldown_floor(self):
        for p in PROFILES.values():
            bot=BotCombat(profile=p)
            bot.equip("kar98k",random.Random(1))
            bot.fired(1.)
            self.assertGreaterEqual(bot.ready_at,1.82-1e-8)
