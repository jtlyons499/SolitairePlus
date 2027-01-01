"""Headless checks for achievement scrollbar interaction and rounded cards."""
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from solitaireplus.menus import achievements_screen as screen


class AchievementsScrollbarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.font.init()

    def setUp(self):
        self.state = screen.state
        self.saved = {key: getattr(self.state, key, None)
                      for key in ("game_mouse_pos", "achievements_scroll_y")}
        self.state.achievements_scroll_y = 0
        self.state.game_mouse_pos = None
        screen.leave()

    def tearDown(self):
        screen.leave()
        for key, value in self.saved.items():
            setattr(self.state, key, value)

    def event(self, kind, pos=None, **data):
        self.state.game_mouse_pos = pos
        screen.handle_event(pygame.event.Event(kind, data))

    def test_thumb_tracks_content_and_reaches_both_ends(self):
        first = screen.scrollbar_thumb_rect(0)
        last = screen.scrollbar_thumb_rect(screen.get_max_scroll())
        inner = screen.SCROLLBAR_RECT.inflate(-6, -6)
        self.assertEqual(first.top, inner.top)
        self.assertEqual(last.bottom, inner.bottom)
        self.assertEqual(first.height, last.height)
        self.assertGreater(first.height, 0)
        self.assertTrue(inner.contains(first))
        self.assertTrue(inner.contains(last))
        self.assertGreater(last.top, first.top)
        self.assertGreater(screen.SCROLLBAR_RECT.left, screen.GRID_RECT.right)
        self.assertLess(screen.SCROLLBAR_RECT.right, 1366)

    def test_drag_moves_to_bottom_and_top_and_releases(self):
        first = screen.scrollbar_thumb_rect(0)
        self.event(pygame.MOUSEBUTTONDOWN, first.center, button=1)
        self.event(pygame.MOUSEMOTION, (first.centerx, screen.SCROLLBAR_RECT.bottom+100), buttons=(1,0,0))
        self.assertEqual(self.state.achievements_scroll_y, screen.get_max_scroll())
        self.event(pygame.MOUSEMOTION, (first.centerx, screen.SCROLLBAR_RECT.top-100), buttons=(1,0,0))
        self.assertEqual(self.state.achievements_scroll_y, 0)
        self.event(pygame.MOUSEBUTTONUP, first.center, button=1)
        self.event(pygame.MOUSEMOTION, (first.centerx, screen.SCROLLBAR_RECT.bottom), buttons=(0,0,0))
        self.assertEqual(self.state.achievements_scroll_y, 0)

    def test_click_track_and_focus_loss(self):
        self.event(pygame.MOUSEBUTTONDOWN, (screen.SCROLLBAR_RECT.centerx,screen.SCROLLBAR_RECT.bottom-1), button=1)
        self.assertEqual(self.state.achievements_scroll_y,screen.get_max_scroll())
        self.event(pygame.WINDOWFOCUSLOST)
        self.assertIsNone(screen._scrollbar_drag["offset"])
        self.event(pygame.MOUSEMOTION, (screen.SCROLLBAR_RECT.centerx,screen.SCROLLBAR_RECT.top), buttons=(1,0,0))
        self.assertEqual(self.state.achievements_scroll_y,screen.get_max_scroll())

    def test_wheel_and_keyboard_still_work(self):
        self.event(pygame.MOUSEWHEEL,y=-1)
        self.assertEqual(self.state.achievements_scroll_y,78)
        self.event(pygame.KEYDOWN,key=pygame.K_END)
        self.assertEqual(self.state.achievements_scroll_y,screen.get_max_scroll())
        self.event(pygame.KEYDOWN,key=pygame.K_HOME)
        self.assertEqual(self.state.achievements_scroll_y,0)
        self.event(pygame.KEYDOWN,key=pygame.K_PAGEDOWN)
        self.assertEqual(self.state.achievements_scroll_y,screen.GRID_RECT.height)

    def test_no_scroll_when_content_fits(self):
        with patch.object(screen,"ACHIEVEMENT_DEFINITIONS",screen.ACHIEVEMENT_DEFINITIONS[:3]):
            self.assertIsNone(screen.scrollbar_thumb_rect(0))
            self.assertEqual(screen.scrollbar_scroll_at(100,0),0)
            self.event(pygame.MOUSEBUTTONDOWN, screen.SCROLLBAR_RECT.center,button=1)
            self.assertIsNone(screen._scrollbar_drag["offset"])

    def test_render_preserves_background_at_rounded_corners_and_shows_thumb(self):
        surface=pygame.Surface((1366,768))
        background=(12,83,20)
        first=screen.ACHIEVEMENT_DEFINITIONS[0]["id"]
        with patch.object(screen,"_load_optional",return_value=None):
            screen.draw_achievements_screen(
                surface,None,{"unlocked":[first],"stats":{}},0,
                lambda **_:surface.fill(background),lambda *a,**k:None,
                lambda *a,**k:None,pygame.font.SysFont(None,60),
                pygame.font.SysFont(None,34),pygame.font.SysFont(None,24))
        for col in (0,1):
            x=screen.GRID_RECT.x+col*(screen.CARD_W+screen.CARD_GAP_X)
            y=screen.GRID_RECT.y
            for dx,dy in ((0,0),(screen.CARD_W-1,0),(0,screen.CARD_H-1),(screen.CARD_W-1,screen.CARD_H-1)):
                self.assertEqual(tuple(surface.get_at((x+dx,y+dy)))[:3],background)
            self.assertNotEqual(tuple(surface.get_at((x+3,y+screen.CARD_H//2)))[:3],background)
        self.assertEqual(tuple(surface.get_at(screen.scrollbar_thumb_rect(0).center))[:3],(205,175,97))


if __name__ == "__main__":
    unittest.main()
