"""Six-player DMH room rules, snapshots and fake-peer integration (no live network)."""
import math
import os
import queue
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame
from solitaireplus.games.dead_mans_hand import pvp, levels


class FakePeer:
    def __init__(self):
        self.inbox=queue.Queue()
        self.sent=[]
        self.code="ABCDEF"
        self.closed=False

    def send(self, message):
        self.sent.append(message)
        return True

    def close(self):
        self.closed=True


def setup_room(count=6):
    room=pvp.DMHRoomAuthority("Host")
    for who in range(1,count):
        assert room.join(who,f"Player {who}")
    assert room.start(100.0)
    return room


def place(room, who, x, y, angle=0):
    row=room.players[who]
    row["pose"].update(x=x,y=y,angle=angle,z=0.0,dead=False)
    row["protected_until"]=0.0
    return dict(row["pose"])


def corridor(room):
    for y,row in enumerate(room.level["map"]):
        for x in range(len(row)-4):
            if row[x:x+4]=="....":
                return x+.5,y+.5
    raise AssertionError("No test corridor")


class DMHRoomRulesTests(unittest.TestCase):
    def test_six_distinct_reachable_spawns_on_every_arena(self):
        for level in levels.LEVELS:
            spawns=pvp.room_spawns(level)
            reachable=levels._reachable_floor(level["map"],level["player"])
            self.assertEqual(len(spawns),6)
            self.assertEqual(len({s[:2] for s in spawns}),6)
            for x,y,_ in spawns:
                self.assertIn((int(x),int(y)),reachable)
                self.assertIsNone(levels.wall_at(level,x,y))

    def test_roster_start_and_waiting(self):
        room=pvp.DMHRoomAuthority("Host")
        self.assertFalse(room.start(100))
        self.assertFalse(room.join(True,"Bad"))
        self.assertTrue(room.select_arena(3))
        self.assertTrue(room.join(12,"Guest"))
        self.assertTrue(room.start(100))
        self.assertFalse(room.select_arena(5))
        self.assertTrue(room.join(19,"Late"))
        self.assertEqual(room.snapshot(19,100)["type"],"waiting")
        self.assertNotIn(19,room.players)
        self.assertTrue(room.leave(12))
        self.assertEqual(room.phase,"finished")
        self.assertEqual(room.winner,0)
        self.assertTrue(room.return_to_lobby())
        self.assertTrue(room.start(120))
        self.assertIn(19,room.players)
        self.assertEqual(room.match,2)

    def test_six_player_limit_and_stable_slots_after_departure(self):
        room=setup_room()
        self.assertFalse(room.join(7,"Seventh"))
        self.assertEqual(len(room.players),6)
        slot=room.players[5]["slot"]
        self.assertTrue(room.leave(2))
        self.assertEqual(room.phase,"playing")
        self.assertEqual(len(room.players),5)
        self.assertEqual(room.players[5]["slot"],slot)
        self.assertTrue(room.join(7,"Late"))
        self.assertEqual(room.snapshot(7,102)["type"],"waiting")

    def test_shot_hits_nearest_only_and_individual_respawn(self):
        room=setup_room(3)
        x,y=corridor(room)
        shot=place(room,0,x,y)
        place(room,1,x+1,y)
        place(room,2,x+2,y)
        room.players[1]["health"]=20
        self.assertTrue(room.accept_shot(0,shot,102,room.match,0))
        self.assertEqual(room.players[0]["score"],1)
        self.assertEqual(room.players[1]["health"],0)
        self.assertEqual(room.players[1]["deaths"],1)
        self.assertEqual(room.players[2]["health"],100)
        self.assertFalse(room.accept_pose(1,shot,102,room.match,0))
        room.update(102+pvp.RESPAWN_SECONDS+.01)
        self.assertEqual(room.players[1]["health"],100)
        self.assertEqual(room.players[1]["generation"],1)
        self.assertEqual(room.players[1]["deaths"],1)
        self.assertFalse(room.accept_pose(1,room.players[1]["pose"],105,room.match,0))
        self.assertTrue(room.accept_pose(1,room.players[1]["pose"],105,room.match,1))

    def test_spawn_protection_and_shot_validation(self):
        room=setup_room(3)
        x,y=corridor(room)
        shot=place(room,0,x,y)
        place(room,1,x+1,y)
        place(room,2,x+2,y)
        room.players[1]["protected_until"]=110
        self.assertFalse(room.accept_shot(0,dict(shot,x=float('nan')),102,room.match,0))
        self.assertFalse(room.accept_shot(0,dict(shot,x=x+2),102,room.match,0))
        self.assertFalse(room.accept_shot(99,shot,102,room.match,0))
        self.assertFalse(room.accept_shot(0,shot,102,room.match+1,0))
        self.assertTrue(room.accept_shot(0,shot,102,room.match,0))
        self.assertTrue(room.accept_shot(0,shot,102,room.match,0))
        self.assertFalse(room.accept_shot(0,shot,102,room.match,0))
        self.assertEqual(room.players[1]["health"],100)
        self.assertEqual(room.players[2]["health"],100)

    def test_finish_stops_damage_and_respawns(self):
        room=setup_room(2)
        x,y=corridor(room)
        shot=place(room,0,x,y)
        place(room,1,x+1,y)
        room.players[0]["score"]=pvp.FIRST_TO_KILLS-1
        room.players[1]["health"]=1
        self.assertTrue(room.accept_shot(0,shot,102,room.match,0))
        self.assertEqual(room.phase,"finished")
        self.assertEqual(room.winner,0)
        room.update(200)
        self.assertEqual(room.players[1]["health"],0)
        self.assertFalse(room.accept_shot(0,shot,200,room.match,0))

    def test_bad_snapshot_rejected(self):
        room=setup_room()
        snapshot=room.snapshot(1,102)
        clean=pvp._clean_room_snapshot(snapshot,1)
        self.assertEqual(len(clean["players"]),6)
        self.assertIsNone(pvp._clean_room_snapshot(dict(snapshot,arena=True),1))
        self.assertIsNone(pvp._clean_room_snapshot(dict(snapshot,dmh_room=False),1))
        self.assertIsNone(pvp._clean_room_snapshot(dict(snapshot,players=snapshot["players"]+[snapshot["players"][0]]),1))
        bad=[dict(row) for row in snapshot["players"]]
        bad[0]["x"]=float('nan')
        self.assertIsNone(pvp._clean_room_snapshot(dict(snapshot,players=bad),1))
        bad=[dict(row) for row in snapshot["players"]]
        bad[1]["slot"]=bad[0]["slot"]
        self.assertIsNone(pvp._clean_room_snapshot(dict(snapshot,players=bad),1))


class DMHRoomViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1366,768))

    def test_host_room_handshake_and_six_player_start(self):
        peer=FakePeer()
        calls=[]
        def opener(*args,**kwargs):
            calls.append(kwargs)
            return peer
        mode=pvp.DeadMansHandRoomMode("Host","",open_peer=opener)
        self.addCleanup(mode.close)
        mode._start(True)
        self.assertEqual(calls[0]["version"],2)
        peer.inbox.put({"type":"room","identity":0,"code":"ABCDEF"})
        for who in range(1,6):
            peer.inbox.put({"type":"peer_joined","identity":who,"name":f"Guest {who}"})
            peer.inbox.put({"type":"action","action":"hello","sender":who,"dmh_room":pvp.DMH_ROOM_PROTOCOL})
        mode._process_network()
        self.assertEqual(len(mode.roster),6)
        self.assertIsNone(mode.game)
        self.assertTrue(mode._host_start_match(100))
        self.assertEqual(len(mode.game.remotes),5)
        self.assertEqual({m["target"] for m in peer.sent if m["type"]=="state"},{1,2,3,4,5})
        peer.inbox.put({"type":"peer_left","identity":2})
        mode._process_network()
        self.assertEqual(len(mode.game.remotes),4)
        self.assertFalse(mode.finished)
        self.assertIn("left",mode.leave_notice)
        mode.draw(pygame.Surface((1366,768)),(0,0))

    def test_guest_generation_and_rematch(self):
        room=setup_room(3)
        mode=pvp.DeadMansHandRoomMode("Guest","")
        self.addCleanup(mode.close)
        mode.identity=1
        self.assertTrue(mode._apply_room(room.snapshot(1,101)))
        game=mode.game
        self.assertEqual(game.side,1)
        self.assertEqual(len(game.remotes),2)
        game.player_angle=.123
        self.assertTrue(mode._apply_room(room.snapshot(1,101.1)))
        self.assertAlmostEqual(game.player_angle,.123)
        room.players[1].update(health=0,dead_until=103)
        self.assertTrue(mode._apply_room(room.snapshot(1,102)))
        self.assertTrue(game.game_over)
        room.update(103.1)
        self.assertTrue(mode._apply_room(room.snapshot(1,103.1)))
        self.assertFalse(game.game_over)
        self.assertEqual(game.generation,1)
        host_pose = room.players[1]["pose"]
        self.assertEqual((game.player_x,game.player_y),(host_pose["x"],host_pose["y"]))
        self.assertAlmostEqual(
            (game.player_angle - host_pose["angle"] + math.pi)
            % (2 * math.pi) - math.pi,
            0.0,
        )
        self.assertAlmostEqual(game.player_z,host_pose["z"])
        self.assertNotEqual((game.player_x,game.player_y),game.spawns[1][:2])
        room.finish(0)
        self.assertTrue(mode._apply_room(room.snapshot(1,104)))
        self.assertTrue(mode.finished)
        old=room.snapshot(1,104)
        room.return_to_lobby()
        self.assertTrue(mode._apply_room(room.snapshot(1,105)))
        self.assertIsNone(mode.game)
        self.assertFalse(mode._apply_room(old))
        room.select_arena(0)
        room.start(106)
        self.assertTrue(mode._apply_room(room.snapshot(1,106)))
        self.assertEqual(mode.game.level_index,0)
        self.assertFalse(mode.finished)
