import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
import pygame
from solitaireplus.games.dead_mans_hand import pvp

class LobbyUsabilityTests(unittest.TestCase):
    def setUp(self):
        self.mode=pvp.DeadMansHandRoomMode("Host", "custom:123", open_peer=Mock())
        self.focus_patch=patch.object(self.mode,"_set_connection_focus",side_effect=lambda field:setattr(self.mode,"focus",field))
        self.focus_patch.start()
        self.addCleanup(self.focus_patch.stop)
    def click(self,rect):
        self.mode._connection_event(SimpleNamespace(type=pygame.MOUSEBUTTONDOWN,button=1),rect.center)
    def text(self,text):
        self.mode._connection_event(SimpleNamespace(type=pygame.TEXTINPUT,text=text),None)
    def test_focus_and_advanced(self):
        m=self.mode
        self.text("abc"); self.assertEqual(m.code,"")
        self.click(m.relay_rect); self.assertIsNone(m.focus)
        self.click(m.code_rect); self.text("a!b2"); self.assertEqual(m.code,"AB2")
        self.click(m._advanced_rect); self.assertTrue(m._advanced_connection)
        self.click(m.relay_rect); self.text("x"); self.assertEqual(m.relay_address,"custom:123x")
        self.click(m._advanced_rect); self.assertIsNone(m.focus)
        self.text("y"); self.assertEqual(m.relay_address,"custom:123x")
    def test_guest_leaves_to_connection_screen(self):
        m=self.mode; old=Mock(); game=Mock(); m.peer=old; m.game=game; m.connected=True
        m._leave_match_to_lobby()
        old.close.assert_called_once(); game.release_mouse.assert_called_once()
        self.assertIsNone(m.peer); self.assertIsNone(m.game); self.assertFalse(m.closed)
        self.assertFalse(m.connected); self.assertFalse(m.leave_menu)
        m._open_peer.assert_not_called()
    def test_host_creates_fresh_room(self):
        m=self.mode; old=Mock(); m.peer=old; m.game=Mock(); m.hosting=True; m.connected=True
        m.room=pvp.DMHRoomAuthority("Host"); m.room.add_bot(); m.settings=dict(m.room.settings)
        m._leave_match_to_lobby()
        old.close.assert_called_once(); self.assertIsNone(m.game); self.assertFalse(m.closed)
        self.assertEqual(m.room.roster,{0:"Host"}); self.assertFalse(m.room.bots)
        self.assertEqual(m.room.phase,"lobby"); self.assertTrue(m.hosting)
        m._open_peer.assert_called_once_with(True,"custom:123","Host","",version=2)
