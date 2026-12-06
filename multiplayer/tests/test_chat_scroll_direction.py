import unittest
from types import SimpleNamespace
import pygame
from mp_chat import MultiplayerChat

class ChatScrollTests(unittest.TestCase):
    def test_up_older_down_newer_two_lines(self):
        chat=MultiplayerChat();chat.visible_lines=2
        table=SimpleNamespace(message={'chat_messages':[{}]*4})
        for delta, expected in [(1,1),(1,2),(1,2),(-1,1),(-1,0),(-1,0)]:
            chat.event(SimpleNamespace(type=pygame.MOUSEWHEEL,y=delta),(0,0),table,(0,0,1,1),(0,0,1,1))
            self.assertEqual(chat.scroll,expected)
