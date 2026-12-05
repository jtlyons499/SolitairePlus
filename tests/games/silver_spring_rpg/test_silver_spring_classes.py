import unittest
from solitaireplus.games.silver_spring_rpg.class_tactics import ClassTactics, COMBOS

class ClassTests(unittest.TestCase):
    def test_combos_are_class_specific_and_next_turn_only(self):
        for cls,(setup,finisher,bonus) in COMBOS.items():
            c=ClassTactics(cls)
            self.assertEqual(c.bonus(finisher,1),0)
            c.commit(setup,1)
            self.assertEqual(c.bonus(finisher,2),bonus)
            self.assertEqual(c.bonus(finisher,3),0)
            self.assertEqual(c.bonus('other',2),0)
            c.commit('d',2)
            self.assertEqual(c.bonus(finisher,2),0)
            self.assertEqual(ClassTactics('knight').bonus(finisher,2),0)
    def test_knight_armor_and_opening(self):
        c=ClassTactics('Knight')
        self.assertEqual(c.armor(8,8),5)
        self.assertEqual(c.armor(10,8),7)
        self.assertEqual(c.bonus('a',2,True),2)
        self.assertEqual(c.gain('d'),4)
    def test_other_class_features(self):
        self.assertEqual(ClassTactics('Rogue').protection('Stinky Bomb',7),3)
        self.assertEqual(ClassTactics('Thief').protection('Pocket Sand',2),0)
        self.assertEqual(ClassTactics('Thief').refund('Spikey Ball on a Stick'),1)
        self.assertEqual(ClassTactics('Dandy').gain('p'),3)
        self.assertEqual(ClassTactics('Dandy').protection('Dandy Dance',7),3)
        self.assertEqual(ClassTactics('Mage').protection('Dandy Dance',7),7)
