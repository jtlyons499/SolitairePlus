import unittest
from types import SimpleNamespace
from room_banter import accept_npc_line

class SharedThrottleTests(unittest.TestCase):
    def test_shared_cooldown_and_recent_duplicate(self):
        state=SimpleNamespace(next_at=0)
        self.assertTrue(accept_npc_line(state,'Nice hand',0))
        self.assertFalse(accept_npc_line(state,'Different line',3000))
        self.assertFalse(accept_npc_line(state,' NICE  HAND ',5000))
        self.assertTrue(accept_npc_line(state,'Different line',5000))
        self.assertFalse(accept_npc_line(state,'Nice hand',10000))
        self.assertTrue(accept_npc_line(state,'Nice hand',30000))
    def test_empty_line_does_not_consume_cooldown(self):
        state=SimpleNamespace(next_at=0)
        self.assertFalse(accept_npc_line(state,'  ',0))
        self.assertTrue(accept_npc_line(state,'Hello',0))
