import unittest
from solitaireplus.games.dead_mans_hand import pvp


class MedalTests(unittest.TestCase):
    def setUp(self):
        self.players={i:{"team":"none","stats":pvp.dmh_new_stats(),"contributors":set(),
                         "medals":pvp.dmh_new_medals(),"medal_state":pvp.dmh_medal_state()}
                      for i in range(3)}

    def kill(self,a,b,now,friendly=False):
        pvp.dmh_record_damage(self.players,a,b,100,friendly,True)
        pvp.dmh_record_medals(self.players,a,b,friendly,now)

    def test_multikills_and_sprees(self):
        for i in range(10): self.kill(0,1+i%2, i*2)
        m=self.players[0]["medals"]
        for key in ("double_kill","triple_kill","overkill","hunting_spree","slaughter_spree","immortal_spree"):
            self.assertEqual(m[key],1,key)

    def test_targeted_and_shame(self):
        for i in range(3): self.kill(0,1,i*10)
        self.assertEqual(self.players[0]["medals"]["targeted"],1)
        self.assertEqual(self.players[1]["medals"]["medal_of_shame"],1)

    def test_death_resets_combo_and_revenge(self):
        self.kill(0,1,1); self.kill(0,1,2); self.kill(1,0,3)
        self.kill(0,1,4)
        self.assertEqual(self.players[0]["medals"]["targeted"],0)
        self.assertEqual(self.players[0]["medals"]["triple_kill"],0)

    def test_friendly_fire(self):
        self.kill(0,1,1,True); self.kill(0,1,2,True)
        self.assertEqual(self.players[0]["medals"],pvp.dmh_new_medals())

    def test_snapshot_and_duplicate_notification(self):
        before=pvp.dmh_new_medals(); after=dict(before,double_kill=1)
        self.assertEqual(pvp.dmh_medal_changes(before,after),["double_kill"])
        self.assertEqual(pvp.dmh_medal_changes(after,after),[])
        self.assertIsNone(pvp.dmh_clean_medals(dict(after,overkill=-1)))
        room=pvp.DMHRoomAuthority("Host"); room.join(1,"Guest"); room.start(100)
        self.assertIsNotNone(pvp._clean_room_snapshot(room.snapshot(0,100),0))
        room.players[0]["medals"]["double_kill"]=1
        room.finish(0); room.return_to_lobby(); room.start(200)
        self.assertEqual(room.players[0]["medals"],before)
