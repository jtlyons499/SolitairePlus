import unittest
from solitaireplus.games.dead_mans_hand import pvp

class HotbarTests(unittest.TestCase):
    def test_slots(self):
        slots=pvp.dmh_hotbar_slots({"scar20"},"scar20")
        self.assertEqual([r[0] for r in slots],["pistol","kar98k","thompson","scar20"])
        self.assertEqual([r[3] for r in slots],["disabled","disabled","disabled","selected"])
        self.assertEqual(slots[-1][1],"sniper")
        slots=pvp.dmh_hotbar_slots({"pistol","kar98k","thompson","scar20"},"kar98k")
        self.assertEqual([r[3] for r in slots],["default","selected","default","default"])
