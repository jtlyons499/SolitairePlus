import unittest
from solitaireplus.games.silver_spring_rpg.boss_tactics import BossTactics, BOSSES
from solitaireplus.games.silver_spring_rpg.combat_intent import CombatIntent

class BossTests(unittest.TestCase):
    def setUp(self):
        self.attack = {'name':'Hit','kind':'attack','stat':'STR','roll':'str'}
        self.enemy = {'HP':30,'MAX_HP':60,'abilities':[self.attack]}
        self.intent = CombatIntent.select(self.attack,1,heavy=False)
    def test_guard_exposed(self):
        b=BossTactics('Cyborg Lincoln'); b.prepare(self.intent,self.enemy,1)
        self.assertEqual(b.direct_damage(10),6)
        b.prepare(self.intent,self.enemy,2); self.assertEqual(b.direct_damage(10),13)
    def test_heal_once(self):
        b=BossTactics('Impatient Pharmacist'); i,_=b.prepare(self.intent,self.enemy,2)
        self.assertEqual(i.action['amount'],12); b.resolved(i.action)
        i,_=b.prepare(self.intent,self.enemy,4); self.assertEqual(i.action,self.attack)
    def test_support_once(self):
        b=BossTactics('Meter Maestro',{'birdie_drone_ready':True,'philly_hacker_ready':True})
        i,_=b.prepare(self.intent,self.enemy,3); self.assertFalse(i.heavy)
        self.assertEqual(b.drone_damage(self.enemy,2),4); self.assertEqual(b.drone_damage(self.enemy,3),0)
        i,_=b.prepare(self.intent,self.enemy,6); self.assertTrue(i.heavy)
        self.assertEqual(b.drain(True,False),2); self.assertEqual(b.drain(True,True),0)
    def test_phase_and_normal(self):
        b=BossTactics('Meter Lord'); self.enemy['HP']=10
        i,notes=b.prepare(self.intent,self.enemy,2); self.assertTrue(i.heavy); self.assertEqual(b.phase,3)
        b=BossTactics('Parking Meter'); i,notes=b.prepare(self.intent,self.enemy,2)
        self.assertEqual(i,self.intent); self.assertEqual(b.direct_damage(8),8); self.assertFalse(notes)
    def test_charge(self):
        b=BossTactics('The Purple Line'); i,_=b.prepare(self.intent,self.enemy,2)
        self.assertIsNone(i.action); self.assertTrue(b.prepare(self.intent,self.enemy,3)[0].heavy)
