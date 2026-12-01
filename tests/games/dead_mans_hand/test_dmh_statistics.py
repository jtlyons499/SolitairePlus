import unittest
from solitaireplus.games.dead_mans_hand import pvp


class StatisticsTests(unittest.TestCase):
    def test_assists_and_streaks(self):
        rows={i:{"team":team,"stats":pvp.dmh_new_stats(),"contributors":set()}
              for i,team in enumerate(("red","red","blue"))}
        rows[0]["stats"]["shots_fired"]=1
        rows[1]["stats"]["shots_fired"]=1
        pvp.dmh_record_damage(rows,0,2,40,False,False)
        pvp.dmh_record_damage(rows,1,2,60,False,True)
        self.assertEqual(rows[0]["stats"]["assists"],1)
        self.assertEqual(rows[1]["stats"]["kills"],1)
        self.assertEqual(rows[1]["stats"]["best_streak"],1)
        self.assertFalse(rows[2]["contributors"])
        self.assertIsNotNone(pvp.dmh_clean_stats(rows[1]["stats"]))

    def test_friendly_fire_not_enemy_kill(self):
        rows={i:{"team":"red","stats":pvp.dmh_new_stats(),"contributors":set()} for i in range(2)}
        pvp.dmh_record_damage(rows,0,1,100,True,True)
        self.assertEqual(rows[0]["stats"]["kills"],0)
        self.assertEqual(rows[0]["stats"]["damage_dealt"],0)

    def test_snapshot_validation(self):
        stats=pvp.dmh_new_stats()
        self.assertIsNotNone(pvp.dmh_clean_stats(stats))
        stats["shots_hit"]=1
        self.assertIsNone(pvp.dmh_clean_stats(stats))

    def test_match_reset_and_snapshot(self):
        room=pvp.DMHRoomAuthority("Host")
        room.join(1,"Guest")
        self.assertTrue(room.start(100))
        snap=room.snapshot(0,100)
        self.assertIsNotNone(pvp._clean_room_snapshot(snap,0))
        self.assertEqual(snap["players"][0]["stats"],pvp.dmh_new_stats())
        room.players[0]["stats"]["damage_dealt"]=42
        room.finish(0)
        room.return_to_lobby()
        room.start(200)
        self.assertEqual(room.players[0]["stats"],pvp.dmh_new_stats())
