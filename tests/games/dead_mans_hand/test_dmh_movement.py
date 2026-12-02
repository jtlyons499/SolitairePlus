import unittest
from types import SimpleNamespace
from collections import defaultdict
import pygame
from solitaireplus.games.dead_mans_hand import game, pvp, levels


class MovementTests(unittest.TestCase):
    def test_jump_parallax(self):
        self.assertGreater(game.vertical_projection_offset(.3, 1), game.vertical_projection_offset(.3, 4))
        self.assertEqual(game.vertical_projection_offset(0, 1), 0)

    def test_relative_jump_projection(self):
        plain = pvp.remote_projection(2, 0, levels.FOV)
        local = pvp.remote_projection(2, 0, levels.FOV, .3, 0)
        remote = pvp.remote_projection(2, 0, levels.FOV, 0, .3)
        equal = pvp.remote_projection(2, 0, levels.FOV, .3, .3)
        self.assertGreater(local[-1], plain[-1])
        self.assertLess(remote[-1], plain[-1])
        self.assertEqual(equal, plain)

    def test_sprint_and_ads(self):
        g = SimpleNamespace(sprint_enabled=True, aiming_down_sights=False, ads_blend=0, SPRINT_MULTIPLIER=1.45)
        keys = defaultdict(bool, {pygame.K_LSHIFT: True})
        scale = game.DeadMansHandGame._movement_scale
        self.assertEqual(scale(g, keys, 1), 1.45)
        self.assertEqual(scale(g, keys, -1), 1)
        g.aiming_down_sights = True
        self.assertEqual(scale(g, keys, 1), 1)
        g.aiming_down_sights = False; g.sprint_enabled = False
        self.assertEqual(scale(g, keys, 1), 1)

    def test_bob_toggle_edge(self):
        g = SimpleNamespace(
            _bob_key_was_down=False,
            head_bob_enabled=True,
            head_bob_offset=1.,
            player_z=0,
            walk_phase=1.,
            ads_blend=0,
            is_sprinting=False
        )
        keys = defaultdict(bool, {pygame.K_b: True})
        update = game.DeadMansHandGame._update_camera_bob

        update(g, .05, keys, True)
        self.assertFalse(g.head_bob_enabled)
        self.assertEqual(g.head_bob_offset, 0)

        update(g, .05, keys, True)
        self.assertFalse(g.head_bob_enabled)

        keys[pygame.K_b] = False
        update(g, .05, keys, True)

        keys[pygame.K_b] = True
        update(g, .05, keys, True)
        self.assertTrue(g.head_bob_enabled)

    def test_room_sprint_setting(self):
        room = pvp.DMHRoomAuthority("Host")
        self.assertFalse(room.settings["sprint"])
        self.assertFalse(room.configure(sprint=1))
        self.assertTrue(room.configure(sprint=True))
        room.join(1, "Guest")
        self.assertTrue(room.start(100))
        self.assertFalse(room.configure(sprint=False))
        self.assertTrue(pvp._clean_room_snapshot(room.snapshot(1,101),1)["settings"]["sprint"])

    def test_room_sprint_speed_limit(self):
        for sprint in (False, True):
            room = pvp.DMHRoomAuthority("Host")
            room.join(1,"Guest"); room.configure(sprint=sprint); room.start(100)
            found = False
            for y,row in enumerate(room.level["map"]):
                for x in range(len(row)-3):
                    if row[x:x+3] == "...":
                        found = True; break
                if found: break
            self.assertTrue(found)
            player = room.players[1]; player["pose"].update(x=x+.5,y=y+.5,ads=0)
            player["pose_at"] = 100
            # .3s allows 1.6475 tiles walking, 2.163875 sprinting.
            pose = dict(player["pose"], x=x+2.35)
            self.assertEqual(room.accept_pose(1,pose,100.3,room.match,player["generation"]), sprint)
