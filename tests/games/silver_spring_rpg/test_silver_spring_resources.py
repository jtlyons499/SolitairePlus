import unittest
from solitaireplus.games.silver_spring_rpg.combat_resources import CombatResources, weapon_terms, resource_name

class ResourceTests(unittest.TestCase):
    def test_cost_and_cooldown(self):
        r = CombatResources()
        self.assertTrue(r.spend("focus", 4, 1, 1))
        self.assertEqual(r.value, 0)
        r.gain(4)
        self.assertFalse(r.spend("focus", 4, 1, 2))
        self.assertEqual(r.value, 4)
        self.assertTrue(r.spend("focus", 4, 1, 3))

    def test_support_and_cap(self):
        r = CombatResources()
        self.assertEqual(weapon_terms({"kind":"support"}), (3,2))
        self.assertTrue(r.spend("heal",3,2,1))
        r.gain(100)
        self.assertEqual(r.value,10)
        self.assertFalse(r.available("heal",3,3))
        self.assertTrue(r.available("heal",3,4))

    def test_independent_encounters(self):
        r = CombatResources()
        r.spend("x",2,1,1)
        self.assertEqual(CombatResources().snapshot(), {"value":4,"max":10})
        self.assertEqual(resource_name("Knight"), "Resolve")
        self.assertEqual(weapon_terms({"kind":"attack"}), (2,1))
