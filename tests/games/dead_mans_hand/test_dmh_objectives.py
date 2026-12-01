import unittest
from solitaireplus.games.dead_mans_hand import pvp


def room(mode, **kw):
    a=pvp.DMHRoomAuthority("Host")
    a.join(1,"Guest"); a.join(2,"Third")
    assert a.configure(mode=mode,**kw)
    assert a.start(100)
    return a


class ObjectiveTests(unittest.TestCase):
    def test_mode_defaults(self):
        a=pvp.DMHRoomAuthority("Host")
        self.assertTrue(a.configure(mode="ffa_one"))
        self.assertEqual(a.settings["duration"],60)
        self.assertFalse(a.configure(duration=0))
        self.assertTrue(a.configure(mode="koth"))
        self.assertEqual((a.settings["duration"],a.settings["kills"]),(180,30))

    def test_one_life_no_respawn_and_round_reset(self):
        a=room("ffa_one",kills=3)
        a.players[1]["health"]=0; a.update(105)
        self.assertEqual(a.players[1]["health"],0)
        a.players[2]["health"]=0; a.update(106)
        self.assertEqual(a.players[0]["round_wins"],1)
        self.assertFalse(a.accept_pose(0,a.players[0]["pose"],107,a.match,0))
        a.update(109)
        self.assertEqual(a.round_number,2)
        self.assertTrue(all(p["health"]==100 and p["generation"]==1 for p in a.players.values()))
        self.assertEqual(a.players[0]["round_wins"],1)
        self.assertFalse(a.accept_pose(0,a.players[0]["pose"],110,a.match,0))

    def test_one_life_match_win(self):
        a=room("ffa_one",kills=3); a.players[0]["round_wins"]=2
        a.players[1]["health"]=a.players[2]["health"]=0; a.update(102)
        self.assertEqual((a.phase,a.winner),("finished",0))

    def test_team_round_and_timeout(self):
        a=room("tdm_one",kills=3)
        for p in a.players.values():
            if p["team"]=="blue": p["health"]=0
        a.update(102)
        self.assertEqual(a.team_scores["red"],1)
        self.assertIsNotNone(pvp._clean_room_snapshot(a.snapshot(1,102),1))
        a.update(105); a.update(165)
        self.assertEqual(a.team_scores["red"],2)

    def test_hill_contested_and_relocation(self):
        a=room("koth",kills=30)
        for p in a.players.values(): p["health"]=0
        for who in (0,1):
            p=a.players[who]; p["health"]=100; p["pose"].update(x=a.hill[0],y=a.hill[1])
        a.players[2]["dead_until"]=132
        a.update(101); self.assertEqual(a.hill_status,"Contested")
        self.assertEqual(a.players[0]["hill_points"],0)
        a.players[1]["health"]=0; a.players[1]["dead_until"]=132
        a.update(102); self.assertEqual(a.players[0]["hill_points"],1)
        old=a.hill; a.update(130); self.assertNotEqual(a.hill,old)
        self.assertIsNotNone(pvp._clean_room_snapshot(a.snapshot(0,130),0))

    def test_hill_score_and_time_limit(self):
        a=room("koth",kills=30)
        for p in a.players.values(): p["health"]=0; p["dead_until"]=999
        p=a.players[0]; p["health"]=100; p["hill_points"]=29; p["pose"].update(x=a.hill[0],y=a.hill[1])
        a.update(101); self.assertEqual((a.phase,a.winner),("finished",0))
        b=room("koth",kills=30); b.players[1]["hill_points"]=2; b.players[0]["score"]=99
        b.update(280); self.assertEqual(b.winner,1)

    def test_team_hill_counts_once_per_second(self):
        a=room("koth_team",kills=30)
        for p in a.players.values():
            p["health"]=100 if p["team"]=="red" else 0; p["dead_until"]=999
            p["pose"].update(x=a.hill[0],y=a.hill[1])
        a.update(101); a.update(101.5); self.assertEqual(a.team_scores["red"],1)
        a.update(102); self.assertEqual(a.team_scores["red"],2)
