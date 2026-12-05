import unittest
from solitaireplus.games.silver_spring_rpg import hud

class HudTests(unittest.TestCase):
    def test_meter_clamps_only_visual_ratio(self):
        self.assertEqual(hud.meter(15, 10), (15, 10, 1.0))
        self.assertEqual(hud.meter(-3, 10)[2], 0.0)
    def test_live_data_and_enemy_initial_max(self):
        state = {"player": {"hp": 8, "max_hp": 10, "xp": 5}}
        enemy = {"HP": 12, "name": "Boss"}
        enemy["HP"] = 3
        d = hud.snapshot(state, enemy, 12)
        self.assertEqual(d["enemy"][1], (3, 12, .25))
        self.assertEqual(d["xp"][1], 18)
        self.assertNotIn("MAX_HP", enemy)
        state["player"]["hp"] = 4
        self.assertEqual(hud.snapshot(state)["hp"][0], 4)
        self.assertIsNone(hud.snapshot(state)["enemy"])
    def test_effects_and_empty_state(self):
        self.assertIsNone(hud.snapshot({}))
        d = hud.snapshot({"player": {"hp": 1}, "effects": [{"source":"Poison", "remaining":2, "to_user":True}, {"remaining":0}]})
        self.assertEqual(d["effects"], [("Poison", 2, True)])
    def test_attack_colors(self):
        self.assertNotEqual(hud.attack_color("Hit (-2)", "ally"), hud.attack_color("Hit (-2)", "enemy"))
        self.assertEqual(hud.attack_color("Heal (+2)", "ally"), (157,216,163))
