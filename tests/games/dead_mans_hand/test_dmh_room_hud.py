import unittest
from solitaireplus.games.dead_mans_hand import room_hud as hud

class RoomHUDTests(unittest.TestCase):
    def test_fraction(self):
        self.assertEqual([hud.fraction(x,100) for x in (-1,0,50,100,120)], [0,0,.5,1,1])
        self.assertEqual(hud.fraction(0,0),0)
    def test_layout(self):
        for w,h in ((1366,768),(1280,720),(1920,1080)):
            areas=hud.layout(w,h)
            for x,y,rw,rh in areas.values():
                self.assertTrue(0<=x<x+rw<=w and 0<=y<y+rh<=h)
            x,y,rw,rh=areas['health']; self.assertLessEqual(x+rw,w//2-180)
            self.assertGreaterEqual(areas['ammo'][0],w//2+180)
    def test_draw(self):
        import pygame
        pygame.font.init()
        surface=pygame.Surface((1366,768))
        fonts={}
        def font(size,bold):
            if (size,bold) not in fonts:
                f=pygame.font.Font(None,size); f.set_bold(bold); fonts[size,bold]=f
            return fonts[size,bold]
        for shield in (None,0,60):
            for reload in (False,True):
                hud.draw_core(surface,font,health=80,shield=shield,shield_max=100,weapon='SCAR-20',ammo=3,mag=10,reloading=reload,reload_progress=.5,mode='TEAM KING OF THE HILL',timer='NO TIMER',subtitle='FIRST TO 50 HILL POINTS',left=('RED',1,hud.RED),right=('BLUE',2,hud.BLUE))
        self.assertEqual(tuple(surface.get_at((40,768-116+67)))[:3],hud.RED)
        self.assertEqual(surface.get_clip(),surface.get_rect())
