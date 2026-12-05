import unittest
from solitaireplus.games.silver_spring_rpg.combat_intent import CombatIntent, incoming_damage, opening_damage

class IntentTests(unittest.TestCase):
    def test_intent_is_snapshot(self):
        action={'name':'Slam','kind':'attack','effect':{'x':1}}
        intent=CombatIntent.select(action,3)
        action['effect']['x']=9
        self.assertEqual(intent.action['effect']['x'],1)
        self.assertEqual(intent.label,'HEAVY: Slam')
        self.assertFalse(CombatIntent.select(action,2).heavy)
        self.assertFalse(CombatIntent.select({'kind':'heal'},3).heavy)

    def test_normal_damage_unchanged(self):
        for raw in range(20):
            for armor in range(12):
                for level in (1,5,20):
                    self.assertEqual(incoming_damage(raw,armor,level),min(max(5,level*5),max(1,int(max(1,raw-armor)*.85))))

    def test_guard_and_heavy(self):
        self.assertEqual(incoming_damage(30,0,1),5)
        self.assertEqual(incoming_damage(30,0,1,heavy=True),8)
        self.assertEqual(incoming_damage(30,0,1,heavy=True,guarded=True),2)
        self.assertEqual(incoming_damage(1,8,1,guarded=True),0)
        self.assertEqual(opening_damage(5,True),7)
        self.assertEqual(opening_damage(5,False),5)
