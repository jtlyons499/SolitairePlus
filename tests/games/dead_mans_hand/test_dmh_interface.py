import unittest
from solitaireplus.games.dead_mans_hand import pvp


class InterfaceTests(unittest.TestCase):
    def test_dropdown_rows(self):
        rows=pvp.dmh_mode_rows(pvp.dmh_room_layout()["options"]["mode"])
        self.assertEqual([key for key,_ in rows],list(pvp.DMH_MODES))
        self.assertTrue(all(r.bottom<=768 for _,r in rows))
        self.assertTrue(all(not a.colliderect(b) for i,(_,a) in enumerate(rows) for _,b in rows[i+1:]))

    def test_killfeed_literal_names(self):
        self.assertEqual(pvp.dmh_killfeed_message("{killer} caught {victim} with {weapon}","{victim}","B","Pistol"),"{victim} caught B with Pistol")
        self.assertEqual(pvp.dmh_killfeed_message("{killer.__class__}","A","B","C"),"{killer.__class__}")

    def test_scroll_direction(self):
        self.assertEqual(pvp.dmh_scroll_step(0,1),-1)
        self.assertEqual(pvp.dmh_scroll_step(0,-2),1)
        self.assertEqual(pvp.dmh_scroll_step(1,0),1)
