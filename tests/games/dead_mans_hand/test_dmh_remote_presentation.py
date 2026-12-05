import unittest
from solitaireplus.games.dead_mans_hand import remote_presentation as r

class RemotePresentationTests(unittest.TestCase):
    def test_generic_art(self):
        self.assertTrue(r.needs_overlay("blue_idle_variant_2.png", "pistol"))
        self.assertTrue(r.needs_overlay("neutral_fire.png", "scar20"))
    def test_authored_and_dead_art(self):
        self.assertFalse(r.needs_overlay("blue_kar98k_idle_variant_2.png", "kar98k"))
        self.assertFalse(r.needs_overlay("red_death.png", "pistol"))
        self.assertFalse(r.needs_overlay("red_idle.png", "unknown"))
    def test_shield_width(self):
        self.assertEqual([r.shield_width(50,s) for s in (-1,0,20,100,200)], [0,0,10,50,50])
    def test_overlay_copies_and_distinguishes_weapons(self):
        import pygame
        source=pygame.Surface((100,140),pygame.SRCALPHA)
        source.fill((190,120,90,255),pygame.Rect(10,10,80,120))
        before=pygame.image.tobytes(source,"RGBA")
        outputs=[pygame.image.tobytes(r.weapon_overlay(source,w),"RGBA") for w in r.WEAPONS]
        self.assertEqual(len(set(outputs)),4)
        self.assertNotIn(before,outputs)
        self.assertEqual(pygame.image.tobytes(source,"RGBA"),before)
