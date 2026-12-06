import math
import unittest
from solitaireplus.games.dead_mans_hand.directional_sprites import (viewing_sector, directional_candidates, DIRECTIONS, is_directional)

class DirectionTests(unittest.TestCase):
    def test_all_eight_angles(self):
        for i in range(8):
            a=i*math.pi/4
            self.assertEqual(viewing_sector(0,0,0,math.cos(a),math.sin(a)),i)
        self.assertEqual(DIRECTIONS[2],('right',False))
        self.assertEqual(DIRECTIONS[6],('right',True))
    def test_rotation_and_hysteresis(self):
        self.assertEqual(viewing_sector(0,0,math.pi/2,0,1),0)
        a=math.radians(24)
        self.assertEqual(viewing_sector(0,0,0,math.cos(a),math.sin(a),0),0)
        a=math.radians(29)
        self.assertEqual(viewing_sector(0,0,0,math.cos(a),math.sin(a),0),1)
    def test_variant_and_mirror_names(self):
        names=directional_candidates('blue','walk1','pistol',3,6)
        self.assertEqual(names[0],('blue_pistol_walk1_right_variant_3.png',True))
        self.assertIn(('blue_idle_right_variant_3.png',True),names)
        self.assertIn(('blue_idle_right.png',True),names)
        self.assertTrue(all(is_directional(n) for n,m in names))
    def test_death_and_legacy(self):
        self.assertEqual(directional_candidates('red','death','pistol',2,4),())
        self.assertEqual(directional_candidates('red','idle','pistol',2,None),())
        self.assertFalse(is_directional('red_idle_variant_2.png'))
        self.assertFalse(is_directional('red_pistol_fire.png'))
        self.assertIn(('neutral_idle_back.png',False),directional_candidates('none','idle','pistol',0,4))
