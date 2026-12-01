import unittest
from solitaireplus.games.dead_mans_hand import pvp


class RecapTests(unittest.TestCase):
    def test_outcomes(self):
        self.assertEqual(pvp.dmh_recap_outcome(0,"none",0,None),"victory")
        self.assertEqual(pvp.dmh_recap_outcome(0,"none",1,None),"defeat")
        self.assertEqual(pvp.dmh_recap_outcome(0,"none",None,None),"draw")
        self.assertEqual(pvp.dmh_recap_outcome(0,"red",None,"red"),"victory")
        self.assertEqual(pvp.dmh_recap_outcome(0,"blue",None,"red"),"defeat")

    def test_stats(self):
        row={"stats":pvp.dmh_new_stats(),"deaths":0,"score":3}
        row["stats"].update(kills=3,shots_fired=8,shots_hit=4,hill_ms=65000,objective_score=5)
        result=dict(pvp.dmh_recap_stats(row,"koth"))
        self.assertEqual(result["ACCURACY"],"50%")
        self.assertEqual(result["K/D RATIO"],"3.00")
        self.assertEqual(result["TIME IN HILL"],"1:05")
        self.assertEqual(result["HILL POINTS"],"5")
        self.assertEqual(dict(pvp.dmh_recap_stats(row,"ffa_one"))["ROUNDS WON"],"5")
        self.assertEqual(dict(pvp.dmh_recap_stats(row,"ffa"))["MATCH SCORE"],"3")

    def test_navigation_layout(self):
        buttons=list(pvp.dmh_recap_layout().values())
        for i,rect in enumerate(buttons):
            self.assertTrue(pvp.pygame.Rect(0,0,1366,768).contains(rect))
            for other in buttons[i+1:]: self.assertFalse(rect.colliderect(other))
