import unittest
from types import SimpleNamespace
from solitaireplus.games.dead_mans_hand import pvp


class BotLobbyTests(unittest.TestCase):
    def setUp(self):
        self.room=pvp.DMHRoomAuthority("Host")
        self.mode=SimpleNamespace(hosting=True,connected=True,room=self.room,
                                  pending_players={},room_layout=pvp.dmh_room_layout())

    def click(self, point):
        return pvp.DeadMansHandRoomMode._bot_lobby_click(self.mode,point)

    def test_add_cycle_remove(self):
        row=self.mode.room_layout["rows"][1]
        self.assertTrue(self.click(row.center))
        who=next(iter(self.room.bots))
        difficulty,remove=pvp.dmh_bot_row_controls(row)
        self.assertTrue(self.click(difficulty.center))
        self.assertEqual(self.room.bots[who].difficulty,"hard")
        self.assertTrue(self.click(remove.center))
        self.assertEqual(len(self.room.roster),1)

    def test_host_only_and_pending_capacity(self):
        row=self.mode.room_layout["rows"][1]
        self.mode.hosting=False
        self.assertFalse(self.click(row.center))
        self.mode.hosting=True
        self.mode.pending_players=dict.fromkeys(range(1,6),"Guest")
        self.assertTrue(self.click(row.center))
        self.assertFalse(self.room.bots)

    def test_guest_snapshot_difficulty(self):
        who=self.room.add_bot(difficulty="easy")
        self.room.join(1,"Guest")
        clean=pvp._clean_room_snapshot(self.room.snapshot(1,100),1)
        self.assertEqual(clean["bot_difficulties"],{who:"easy"})
        self.assertTrue(self.room.set_bot_difficulty(who,"hard"))
        self.room.start(100)
        self.assertFalse(self.room.set_bot_difficulty(who,"easy"))
        clean=pvp._clean_room_snapshot(self.room.snapshot(1,100),1)
        self.assertEqual(clean["bot_difficulties"],{who:"hard"})

    def test_invalid_metadata(self):
        who=self.room.add_bot()
        snap=self.room.snapshot(0,100)
        snap["roster"][0]["bot_difficulty"]="easy"
        self.assertIsNone(pvp._clean_room_snapshot(snap,0))
        snap=self.room.snapshot(0,100)
        snap["roster"][1]["bot_difficulty"]="invalid"
        self.assertIsNone(pvp._clean_room_snapshot(snap,0))

    def test_team_row_remains_available(self):
        who=self.room.add_bot()
        row=self.mode.room_layout["rows"][1]
        self.assertFalse(self.click((row.x+70,row.centery)))
        self.assertTrue(self.room.assign_team(who,"red"))
