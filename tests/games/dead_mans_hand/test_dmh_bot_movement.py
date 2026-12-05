import math
import unittest

from solitaireplus.games.dead_mans_hand import levels
from solitaireplus.games.dead_mans_hand.room_bots import RoomBot


class BotMovementTests(unittest.TestCase):
    def setUp(self):
        self.level = {"map": ("11111", "1...1", "1...1", "1...1", "11111")}
        self.bot = RoomBot(2147483647)
        self.bot.observe(1, {"generation": 0, "health": 100})
        self.pose = dict(x=2.5, y=2.5, z=0., angle=0., weapon="pistol", dead=False)

    def test_moves_and_caps_stall(self):
        result = self.bot.movement_pose(self.level, self.pose, 10., 2., .24)
        self.assertAlmostEqual(result["x"], 2.7)
        self.assertEqual(result["weapon"], "pistol")
        self.assertIsNone(self.bot.movement_pose(self.level, self.pose, 0., 2., .24))

    def test_wall_turn_and_footprint(self):
        pose = dict(self.pose, x=3.7)
        start = dict(pose)
        for _ in range(60):
            pose = self.bot.movement_pose(self.level, pose, .05, 2., .24)
            self.assertEqual(levels.support_height(self.level, pose["x"], pose["y"], .24, 0.), 0.)
        self.assertGreater(math.hypot(pose["x"]-start["x"], pose["y"]-start["y"]), .2)

    def test_lifecycle_resets_heading(self):
        self.bot.heading = 1.
        self.bot.observe(1, {"generation": 0, "health": 0})
        self.assertIsNone(self.bot.movement_pose(self.level, self.pose, .05, 2., .24))
        self.bot.observe(1, {"generation": 1, "health": 100})
        self.assertIsNone(self.bot.heading)


class RoomMovementTests(unittest.TestCase):
    def test_authoritative_snapshot_and_dead_bot(self):
        from solitaireplus.games.dead_mans_hand import pvp
        room = pvp.DMHRoomAuthority("Host")
        identity = room.add_bot()
        self.assertTrue(room.start(100.))
        row = room.players[identity]
        initial = dict(row["pose"])
        # Isolate locomotion from combat while keeping snapshots valid.
        host = dict(room.players[0]["pose"])
        for i in range(1, 101):
            now = 100. + i*.05
            room.players[0]["protected_until"] = now + pvp.SPAWN_PROTECTION_SECONDS
            room.update(now)
        self.assertGreater(math.hypot(row["pose"]["x"]-initial["x"], row["pose"]["y"]-initial["y"]), .01)
        self.assertEqual(room.players[0]["pose"], host)
        snapshot = room.snapshot(0, 105.)
        self.assertIsNotNone(pvp._clean_room_snapshot(snapshot, 0))
        item = next(p for p in snapshot["players"] if p["id"] == identity)
        self.assertEqual(item["x"], row["pose"]["x"])
        row.update(health=0, dead_until=110.)
        dead = dict(row["pose"])
        room.update(106.)
        self.assertEqual(row["pose"], dead)
