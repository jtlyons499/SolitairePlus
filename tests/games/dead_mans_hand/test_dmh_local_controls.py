import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from solitaireplus.games.dead_mans_hand import local_controls as c

class LocalControlsTests(unittest.TestCase):
    def test_persistence(self):
        with TemporaryDirectory() as directory:
            p=Path(directory)/"settings.json"
            self.assertEqual(c.load(p),.75)
            c.save(2.25,p); self.assertEqual(c.load(p),2.25)
            p.write_text('{"mouse_sensitivity":NaN}')
            self.assertEqual(c.load(p),.75)
            p.write_text('bad'); self.assertEqual(c.load(p),.75)
    def test_slider(self):
        self.assertEqual(c.slider_value(0,10,100),.25)
        self.assertEqual(c.slider_value(110,10,100),3.)
        self.assertEqual(c.slider_value(60,10,100),1.6)
        self.assertEqual(c.clean(True),.75)
    def test_audio(self):
        self.assertEqual(c.shot_gain(0),1.)
        self.assertGreater(c.shot_gain(5),c.shot_gain(15))
        self.assertLess(c.shot_gain(15),.2)
        self.assertEqual(c.shot_gain(30),0.)
        self.assertEqual(c.weapon_gain("scar20_shot"),.6)
        self.assertEqual(c.weapon_gain("pistol_shot"),1.)

    def test_drag_and_reset(self):
        import pygame
        from types import SimpleNamespace
        from unittest.mock import patch
        game=SimpleNamespace(mouse_sensitivity=.75)
        r=c.slider_rect()
        with patch.object(c,"save") as save:
            self.assertTrue(c.handle_slider(game,(r.left,r.centery),pygame.event.Event(pygame.MOUSEBUTTONDOWN,button=1)))
            self.assertEqual(game.mouse_sensitivity,.25)
            self.assertTrue(c.handle_slider(game,(r.right+100,r.centery),pygame.event.Event(pygame.MOUSEMOTION,buttons=(1,0,0))))
            self.assertEqual(game.mouse_sensitivity,3.)
            save.assert_not_called()
            self.assertTrue(c.handle_slider(game,(r.right+100,r.centery),pygame.event.Event(pygame.MOUSEBUTTONUP,button=1)))
            save.assert_called_once_with(3.)
            self.assertFalse(game._sensitivity_drag)
            self.assertTrue(c.handle_slider(game,c.reset_rect().center,pygame.event.Event(pygame.MOUSEBUTTONDOWN,button=1)))
            self.assertEqual(game.mouse_sensitivity,.75)
            save.assert_called_with(.75)
            self.assertFalse(c.handle_slider(game,(r.left,r.centery),pygame.event.Event(pygame.MOUSEMOTION,buttons=(0,0,0))))

    def test_finish_drag(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        game=SimpleNamespace(mouse_sensitivity=1.25,_sensitivity_drag=True)
        with patch.object(c,"save") as save:
            c.finish_slider(game)
            c.finish_slider(game)
            save.assert_called_once_with(1.25)
            self.assertFalse(game._sensitivity_drag)
