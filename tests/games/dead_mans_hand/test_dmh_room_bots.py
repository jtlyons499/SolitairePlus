import unittest
from types import SimpleNamespace
from solitaireplus.games.dead_mans_hand import pvp
from solitaireplus.games.dead_mans_hand.room_bots import BOT_IDS


class RoomBotTests(unittest.TestCase):
    def test_capacity_and_reserved_ids(self):
        room = pvp.DMHRoomAuthority("Host")
        self.assertFalse(room.join(BOT_IDS[0], "Guest"))
        self.assertIsNone(room.add_bot(difficulty="invalid"))
        ids = [room.add_bot() for _ in range(5)]
        self.assertEqual(len(set(ids)), 5)
        self.assertTrue(all(i in BOT_IDS for i in ids))
        self.assertIsNone(room.add_bot())
        self.assertFalse(room.join(1, "Guest"))
        self.assertTrue(room.remove_bot(ids[0]))
        self.assertTrue(room.join(1, "Guest"))
        self.assertFalse(room.remove_bot(1))

    def test_host_only_match_and_snapshot(self):
        room = pvp.DMHRoomAuthority("Host")
        bot = room.add_bot("Test Bot", "hard")
        self.assertTrue(room.start(100))
        self.assertEqual(room.bots[bot].difficulty, "hard")
        self.assertTrue(room.bots[bot].alive)
        self.assertEqual(room.bots[bot].match, room.match)
        self.assertIsNone(room.add_bot())
        self.assertFalse(room.remove_bot(bot))
        self.assertIsNotNone(pvp._clean_room_snapshot(room.snapshot(0, 100), 0))
        self.assertEqual(len(room.players), 2)
        self.assertNotEqual(room.players[0]["slot"], room.players[bot]["slot"])

    def test_death_respawn_and_rematch(self):
        room = pvp.DMHRoomAuthority("Host")
        bot = room.add_bot()
        room.start(100)
        row = room.players[bot]
        row.update(health=0, dead_until=105)
        row["pose"]["dead"] = True
        room.update(101)
        self.assertFalse(room.bots[bot].alive)
        generation = row["generation"]
        room.update(106)
        self.assertTrue(room.bots[bot].alive)
        self.assertEqual(room.bots[bot].generation, generation+1)
        room.finish(0)
        self.assertFalse(room.bots[bot].alive)
        self.assertTrue(room.return_to_lobby())
        self.assertIsNone(room.bots[bot].match)
        self.assertTrue(room.start(200))
        self.assertEqual(room.bots[bot].match, room.match)
        self.assertEqual(room.bots[bot].generation, 0)

    def test_no_network_packets_to_bots(self):
        room = pvp.DMHRoomAuthority("Host")
        room.add_bot()
        room.join(1, "Guest")
        sent = []
        mode = SimpleNamespace(room=room, peer=SimpleNamespace(send=sent.append))
        pvp.DeadMansHandRoomMode._send_room(mode, 100)
        self.assertEqual([packet["target"] for packet in sent], [1])

    def test_bot_removal_is_consistent(self):
        room = pvp.DMHRoomAuthority("Host")
        bot = room.add_bot()
        self.assertTrue(room.remove_bot(bot))
        self.assertNotIn(bot, room.bots)
        self.assertNotIn(bot, room.roster)
        self.assertNotIn(bot, room.teams)
        self.assertFalse(room.start(100))
