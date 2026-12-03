import unittest
import random
import tempfile
from pathlib import Path
from types import SimpleNamespace
from solitaireplus.games.poker import npc_banter


class AlwaysReply(random.Random):
    def random(self):
        return 0.0
    def choice(self, seq):
        return seq[0]


class BanterTests(unittest.TestCase):
    def setUp(self):
        self.pool = npc_banter.ReplyPool()
        self.pool.lines = {"raise": {"balanced": ["Hello {speaker}"], "aggressive": ["Bring it on, {speaker}"]}}
        self.game = SimpleNamespace(hand_number=1, npcs=[{"name":"A"}, {"name":"B", "game_personality":"aggressive"}], npc_busted=[False,False], get_table_player_name=lambda seat: ["A","B"][seat-1])
        self.banter = npc_banter.TableBanter(self.pool, AlwaysReply())

    def test_reply_not_self_and_speed(self):
        name, line, delay = self.banter.reply(self.game,"A","raise",0,600)
        self.assertEqual(name,"B")
        self.assertIn("A",line)
        self.assertEqual(delay,330)
        other = npc_banter.TableBanter(self.pool, AlwaysReply())
        self.assertGreater(other.reply(self.game,"A","raise",0,1800)[2],delay)

    def test_cooldown_and_hand_limit(self):
        self.assertIsNotNone(self.banter.reply(self.game,"A","raise",0,1200))
        self.assertIsNone(self.banter.reply(self.game,"A","raise",100,1200))
        self.assertIsNotNone(self.banter.reply(self.game,"A","raise",5000,1200))
        self.assertIsNone(self.banter.reply(self.game,"A","raise",10000,1200))
        self.game.hand_number = 2
        self.assertIsNotNone(self.banter.reply(self.game,"A","raise",10000,1200))

    def test_busted_and_unknown(self):
        self.assertIsNone(self.banter.reply(self.game,"human","raise",0,600))
        self.game.npc_busted[1] = True
        self.assertIsNone(self.banter.reply(self.game,"A","raise",0,600))

    def test_invalid_pool_safe(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"bad.json"
            path.write_text("not json",encoding="utf-8")
            self.assertEqual(npc_banter.ReplyPool(path).lines,{})
