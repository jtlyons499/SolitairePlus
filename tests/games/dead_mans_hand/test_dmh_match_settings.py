import os
import unittest
os.environ.setdefault("SDL_VIDEODRIVER","dummy")
os.environ.setdefault("SDL_AUDIODRIVER","dummy")
import pygame
from solitaireplus.games.dead_mans_hand import pvp


def room(mode="ffa", **kw):
    a=pvp.DMHRoomAuthority("Host")
    for i in (1,2,3): a.join(i,str(i))
    assert a.configure(mode=mode,**kw)
    return a


def shot_at(a, target=1):
    for y,row in enumerate(a.level["map"]):
        for x in range(len(row)-2):
            if row[x:x+3]=="...":
                a.players[0]["pose"].update(x=x+.5,y=y+.5,angle=0,dead=False)
                a.players[target]["pose"].update(x=x+1.5,y=y+.5,angle=0,dead=False)
                a.players[target]["protected_until"]=0
                for who,p in a.players.items():
                    if who not in (0,target): p["health"]=0
                return dict(a.players[0]["pose"])
    raise AssertionError("No corridor")


class MatchSettingsTests(unittest.TestCase):
    def test_settings_and_lock(self):
        a=room(duration=120,kills=10,weapon="scar20")
        self.assertFalse(a.configure(duration=True))
        self.assertFalse(a.configure(kills=50))
        self.assertTrue(a.start(100))
        self.assertFalse(a.configure(kills=15))
        self.assertFalse(a.assign_team(1,"red"))
        self.assertEqual(a.players[0]["pose"]["weapon"],"scar20")
        self.assertFalse(a.accept_pose(0,dict(a.players[0]["pose"],weapon="pistol"),101,a.match,0))
        self.assertFalse(a.accept_shot(0,dict(a.players[0]["pose"],weapon="pistol"),101,a.match,0))
        self.assertIsNotNone(pvp._clean_room_snapshot(a.snapshot(1,101),1))

    def test_ffa_timer_and_tie(self):
        a=room(duration=120,kills=10); a.start(100)
        a.players[2]["score"]=3
        a.update(220)
        self.assertEqual((a.phase,a.winner),("finished",2))
        a.return_to_lobby(); a.start(300); a.update(420)
        self.assertIsNone(a.winner)
        self.assertIsNotNone(pvp._clean_room_snapshot(a.snapshot(1,420),1))

    def test_friendly_fire_modes(self):
        damage = pvp.PVP_DAMAGE["pistol"]
        for ff,health in ((0,100),(50,100 - (damage + 1) // 2),(100,100 - damage)):
            a=room("tdm",friendly_fire=ff,kills=15)
            a.assign_team(1,"red"); a.start(100)
            shot=shot_at(a)
            self.assertTrue(a.accept_shot(0,shot,102,a.match,0))
            self.assertEqual(a.players[1]["health"],health)
            self.assertEqual(a.team_scores["red"],0)

    def test_enemy_kill_and_team_win(self):
        a=room("tdm",kills=15); a.assign_team(1,"blue"); a.start(100)
        shot=shot_at(a); a.players[1]["health"]=1; a.team_scores["red"]=14
        self.assertTrue(a.accept_shot(0,shot,102,a.match,0))
        self.assertEqual(a.team_scores["red"],15)
        self.assertEqual(a.winner_team,"red")
        self.assertIsNotNone(pvp._clean_room_snapshot(a.snapshot(0,102),0))

    def test_uneven_teams_and_timer(self):
        a=room("tdm",duration=120,kills=30)
        for i in a.roster: self.assertTrue(a.assign_team(i,"red"))
        self.assertTrue(a.start(100)); a.update(101)
        self.assertEqual(a.phase,"playing")
        a.team_scores["red"]=3; a.update(220)
        self.assertEqual(a.winner_team,"red")

    def test_snapshot_rejects_invalid_settings(self):
        a=room(); a.start(100); snap=a.snapshot(1,101)
        self.assertIsNone(pvp._clean_room_snapshot(dict(snap,settings=dict(snap["settings"],duration=True)),1))
        self.assertIsNone(pvp._clean_room_snapshot(dict(snap,team_scores={"red":-1,"blue":0}),1))

    def test_renderer_restricts_weapons(self):
        pygame.init(); pygame.display.set_mode((1366,768))
        g=pvp.DMHRoomGame(0,0,pvp.ARENA_LEVEL_INDEX)
        g.apply_settings(pvp.match_settings(weapon="kar98k"))
        self.assertEqual(g.current_weapon_id,"kar98k")
        g.switch_weapon("pistol")
        self.assertEqual(g.current_weapon_id,"kar98k")
        g.respawn(0)
        self.assertEqual(g.owned_weapons,{"kar98k"})
