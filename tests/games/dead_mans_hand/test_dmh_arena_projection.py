import pygame
"""Regression tests for DMH projection and selectable duel arenas (no live network)."""
import math
import unittest

from solitaireplus.games.dead_mans_hand import pvp, levels


class ArenaProjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1366, 768))

    def test_all_arena_spawns_are_distinct_and_reachable(self):
        for level in levels.LEVELS:
            a, b = pvp._spawn_pair(level)
            reachable = levels._reachable_floor(level["map"], level["player"])
            self.assertNotEqual(a[:2], b[:2])
            for x, y, _ in (a, b):
                self.assertIn((int(x), int(y)), reachable)
                self.assertIsNone(levels.wall_at(level, x, y))

    def test_projection_grows_nearby_and_under_ads(self):
        normal = pvp.remote_projection(4, 0, levels.FOV)
        close = pvp.remote_projection(1, 0, levels.FOV)
        ads = pvp.remote_projection(4, 0, levels.FOV / 2)
        self.assertGreater(close[3], normal[3])
        self.assertGreater(ads[3], normal[3])
        self.assertAlmostEqual(ads[3], 2 * normal[3], delta=1)
        self.assertGreater(pvp.remote_projection(.2, 0, levels.FOV)[3], 132)
        self.assertLessEqual(pvp.remote_projection(.05, 0, levels.FOV / 4)[3], levels.RENDER_HEIGHT * 3)
        self.assertIsNone(pvp.remote_projection(2, math.pi, levels.FOV))

    def test_arena_index_validation(self):
        for bad in (True, -1, len(levels.LEVELS), "5", 5.0, None):
            self.assertIsNone(pvp._arena_index(bad))
        self.assertEqual(pvp._arena_index(0), 0)
        self.assertEqual(pvp._arena_index(len(levels.LEVELS)-1), len(levels.LEVELS)-1)

    def test_game_changes_arena_and_respawns(self):
        game = pvp.PvPGame(1)
        game.select_arena(0)
        self.assertIs(game.level, levels.LEVELS[0])
        self.assertEqual((game.player_x, game.player_y), game.spawns[1][:2])
        self.assertEqual(game.enemies, [])
        self.assertEqual(game.pickups, [])
        self.assertEqual(game.health, 100)

    def test_host_state_selects_arena_and_locks_it(self):
        host = pvp.DeadMansHandPvPMode("Host", "")
        host.hosting = True
        host.game = pvp.PvPGame(0, 0)
        guest = pvp.DeadMansHandPvPMode("Guest", "")
        guest.game = pvp.PvPGame(1)
        message = host._host_state()
        guest._on_host_state(message)
        self.assertEqual(guest.game.level_index, 0)
        self.assertEqual((guest.game.player_x, guest.game.player_y), guest.game.spawns[1][:2])
        self.assertTrue(guest._arena_locked)
        guest._on_host_state(dict(message, arena=1))
        self.assertEqual(guest.game.level_index, 0)
        host._on_guest_action({"action": "pose", "pose": guest.game.local_pose(), "arena": 5})
        self.assertIsNone(host.remote_pose)
        host._on_guest_action({"action": "pose", "pose": guest.game.local_pose(), "arena": 0})
        self.assertIsNotNone(host.remote_pose)
