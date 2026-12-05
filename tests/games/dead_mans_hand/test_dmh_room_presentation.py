import unittest
from solitaireplus.games.dead_mans_hand import room_presentation as rp

class RoomPresentationTests(unittest.TestCase):
    def test_friendly(self):
        for team in ("red","blue"):
            self.assertTrue(rp.friendly_player(team,team))
            self.assertFalse(rp.friendly_player(team,team,True))
        self.assertFalse(rp.friendly_player("none","none"))
        self.assertFalse(rp.friendly_player("red","blue"))
    def test_corpses(self):
        self.assertTrue(rp.corpse_visible(True,False,.2,0))
        self.assertFalse(rp.corpse_visible(True,True,.35,0))
        self.assertTrue(rp.corpse_visible(False,True,0,.81))
        self.assertFalse(rp.corpse_visible(False,True,0,.8))
        self.assertTrue(rp.corpse_visible(False,False,5,0))
    def test_counts(self):
        rows=[dict(team="red",dead=False),dict(team="red",dead=True),dict(team="blue",dead=False)]
        self.assertEqual(rp.alive_counts(rows),{"all":(2,3),"red":(1,2),"blue":(1,1)})
        self.assertEqual(rp.alive_counts([dict(team="none",dead=False)])["all"],(1,1))
    def test_outline(self):
        try:
            import pygame
        except ImportError:
            self.skipTest("pygame unavailable")
        source=pygame.Surface((40,40),pygame.SRCALPHA)
        pygame.draw.rect(source,(200,0,0,255),(10,10,20,20))
        result=rp.friendly_outline(source)
        self.assertEqual(result.get_size(),source.get_size())
        self.assertEqual(tuple(result.get_at((20,20))),(200,0,0,255))
        self.assertGreater(result.get_at((9,20)).g,0)
        self.assertEqual(source.get_at((9,20)).a,0)
