import unittest
import random
from solitaireplus.games.dead_mans_hand import multiplayer_balance as b
from solitaireplus.games.dead_mans_hand.bot_combat import BotCombat
from solitaireplus.games.dead_mans_hand.weapons import WEAPON_DEFINITIONS as campaign

class MultiplayerBalanceTests(unittest.TestCase):
    def test_weapons(self):
        self.assertEqual(b.PVP_DAMAGE,dict(pistol=28,kar98k=68,thompson=14,scar20=56))
        self.assertEqual(b.WEAPON_DEFINITIONS["scar20"]["mag_size"],5)
        self.assertEqual(b.WEAPON_DEFINITIONS["thompson"]["mag_size"],20)
        self.assertEqual(b.WEAPON_DEFINITIONS["scar20"]["fire_interval"],1.)
        self.assertEqual(campaign["scar20"]["mag_size"],10)
        self.assertEqual(campaign["thompson"]["mag_size"],30)
    def test_shields(self):
        self.assertEqual([b.shield_capacity(x) for x in (False,True,200)],[0,100,200])
        for x in (1,100,201,-1,200.,"200",None):
            self.assertFalse(b.valid_shields(x))
    def test_bot_sniper(self):
        bot=BotCombat(); rng=random.Random(1)
        bot.equip("scar20",rng)
        self.assertEqual(bot.ammo,5)
        bot.fired(1.)
        self.assertGreaterEqual(bot.ready_at,2.)
    def test_speed(self):
        self.assertEqual(b.MOVE_SCALE,.9)
