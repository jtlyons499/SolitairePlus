"""Release matrix for mixed human/bot rooms and guest snapshot compatibility."""
import copy
import unittest
from solitaireplus.games.dead_mans_hand import pvp


class DMHReleaseMatrixTests(unittest.TestCase):
    def test_mixed_room_lifecycle(self):
        for mode in pvp.DMH_MODES:
            for shields, capacity in ((False, 0), (True, 100), (200, 200)):
                with self.subTest(mode=mode, shields=shields):
                    room = pvp.DMHRoomAuthority("Host")
                    self.assertTrue(room.join(1, "Guest"))
                    bot = room.add_bot("Bot", "hard")
                    self.assertIsNotNone(bot)
                    self.assertTrue(room.configure(mode=mode, shields=shields))
                    self.assertTrue(room.assign_team(1, "blue"))
                    self.assertTrue(room.assign_team(bot, "red"))
                    self.assertIsNotNone(pvp._clean_room_snapshot(room.snapshot(1, 100), 1))
                    self.assertTrue(room.start(100))
                    self.assertEqual(len(room.players), 3)
                    self.assertEqual(len({(r["pose"]["x"], r["pose"]["y"]) for r in room.players.values()}), 3)
                    self.assertTrue(all(r["shield"] == capacity for r in room.players.values()))
                    self.assertIsNotNone(pvp._clean_room_snapshot(room.snapshot(1, 100), 1))
                    self.assertFalse(room.configure(shields=False))
                    match = room.match
                    if mode in pvp.DMH_TEAMS:
                        room.finish_team("red")
                    else:
                        room.finish(0)
                    self.assertIsNotNone(pvp._clean_room_snapshot(room.snapshot(1, 101), 1))
                    self.assertTrue(room.return_to_lobby())
                    self.assertFalse(room.players)
                    self.assertIsNotNone(pvp._clean_room_snapshot(room.snapshot(1, 102), 1))
                    self.assertTrue(room.start(200))
                    self.assertEqual(room.match, match + 1)
                    self.assertTrue(all(r["generation"] == 0 for r in room.players.values()))
                    self.assertIsNotNone(pvp._clean_room_snapshot(room.snapshot(1, 200), 1))

    def test_incompatible_and_malformed_snapshots(self):
        room = pvp.DMHRoomAuthority("Host")
        self.assertTrue(room.join(1, "Guest"))
        self.assertTrue(room.start(100))
        raw = room.snapshot(1, 100)
        self.assertIsNotNone(pvp._clean_room_snapshot(raw, 1))
        for version in (pvp.DMH_ROOM_PROTOCOL-1, pvp.DMH_ROOM_PROTOCOL+1, True, str(pvp.DMH_ROOM_PROTOCOL), None):
            bad = dict(raw, dmh_room=version)
            self.assertIsNone(pvp._clean_room_snapshot(bad, 1))
        bad = copy.deepcopy(raw)
        bad["settings"]["shields"] = 201
        self.assertIsNone(pvp._clean_room_snapshot(bad, 1))
        self.assertIsNone(pvp._clean_room_snapshot(raw, 99))
