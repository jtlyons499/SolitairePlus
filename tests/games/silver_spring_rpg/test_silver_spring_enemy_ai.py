import random
import unittest
from solitaireplus.games.silver_spring_rpg.enemy_ai import EnemyBrain, personality, redundant

class EnemyAITests(unittest.TestCase):
    def setUp(self):
        self.attack = {'name':'Hit','kind':'attack','stat':'STR'}
        self.debuff = {'name':'Slow','kind':'support','effect':{'enemy_dex_mod':-2}}
        self.enemy = {'HP':10,'MAX_HP':20,'abilities':[self.attack,self.debuff],'ai_weights':[1,1]}
        self.player = {'hp':10,'max_hp':20}
    def pick(self, brain, turn, effects=()):
        return brain.select(self.enemy,effects,self.player,{'STR':6},turn,random.Random(42))
    def test_variants_and_styles(self):
        self.assertEqual(personality('Tiny Green Ghoul'),'berserker')
        self.assertEqual(personality('Parking Meter Boss'),'defender')
        self.assertEqual(personality('Unknown'),'balanced')
    def test_heavy_cadence_and_intent_lock(self):
        self.enemy['ai_weights']=[1,0]
        brain=EnemyBrain('berserker')
        self.assertFalse(self.pick(brain,1).heavy)
        intent=self.pick(brain,2)
        self.assertTrue(intent.heavy)
        self.assertIs(intent,self.pick(brain,2))
        self.assertFalse(self.pick(brain,3).heavy)
        self.assertTrue(self.pick(brain,4).heavy)
        brain=EnemyBrain('defender')
        self.assertFalse(self.pick(brain,3).heavy)
        self.assertTrue(self.pick(brain,4).heavy)
    def test_redundant_debuff(self):
        effect={'to_user':True,'remaining':1,'mods':{'usr_dex_mod':-2}}
        self.assertTrue(redundant(self.debuff,[effect]))
        self.assertFalse(redundant(self.debuff,[dict(effect,remaining=0)]))
        self.assertFalse(redundant(self.debuff,[dict(effect,to_user=False)]))
    def test_heal_not_wasted_at_full_health(self):
        self.enemy.update(HP=20,abilities=[{'name':'Heal','kind':'heal'},self.attack],ai_weights=[100,1])
        self.assertEqual(self.pick(EnemyBrain('balanced'),1).action['name'],'Hit')
    def test_support_never_heavy(self):
        self.enemy['ai_weights']=[0,1]
        self.assertFalse(self.pick(EnemyBrain('controller'),3).heavy)
