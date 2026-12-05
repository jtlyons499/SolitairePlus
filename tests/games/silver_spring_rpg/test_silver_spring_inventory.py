import unittest
from solitaireplus.games.silver_spring_rpg import inventory_view as v

class InventoryViewTests(unittest.TestCase):
    def test_indices(self):
        items = [{"type":"junk","name":"Paper"},{"type":"heal","name":"Potion","qty":3,"amount":8}]
        self.assertEqual(v.item_options(items,"H"),[("2","Potion x3 | +8 HP")])
        self.assertEqual(len(v.category_options(items)),2)
    def test_effects(self):
        self.assertEqual(v.effects_text({"enemy_str_mod":-2,"duration_turns":3}),"ENEMY STR -2 / 3T")
    def test_weapon(self):
        self.assertIn("Bonus +2",v.weapon_label({"name":"Stick","bonus":2,"stat":"STR"}))
    def test_unknown(self):
        self.assertEqual(v.category({}),"M")
        self.assertEqual(v.item_label({}),"Unknown x1")
