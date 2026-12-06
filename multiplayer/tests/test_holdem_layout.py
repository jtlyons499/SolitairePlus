import unittest
from holdem_layout import SEAT_PANELS, HOLE_CARDS, POSITIONS, BET_POINTS, POT_POINT


def overlaps(a,b):
    x,y,w,h=a;u,v,r,s=b
    return x<u+r and u<x+w and y<v+s and v<y+h


class HoldemLayoutTests(unittest.TestCase):
    def test_six_seats_and_cards_inside_canvas(self):
        self.assertEqual(len(SEAT_PANELS),6)
        self.assertEqual(len(HOLE_CARDS),6)
        for x,y,w,h in SEAT_PANELS:
            self.assertTrue(0<=x<x+w<=1366 and 0<=y<y+h<=768)
        for x,y,w,h,step in HOLE_CARDS:
            self.assertTrue(0<=x<x+step+w<=1366 and 0<=y<y+h<=768)

    def test_static_regions_do_not_overlap(self):
        regions=list(SEAT_PANELS)+[(x,y,w+step,h) for x,y,w,h,step in HOLE_CARDS]
        regions += [(416,350,532,140),(500,296,386,48),(20,610,365,140),(920,530,420,220),(405,494,510,50)]
        for i,a in enumerate(regions):
            for b in regions[i+1:]:
                self.assertFalse(overlaps(a,b),(a,b))

    def test_animation_origins_match_seats(self):
        self.assertEqual(len(BET_POINTS),6)
        for (x,y,w,h),(px,py) in zip(SEAT_PANELS,POSITIONS):
            self.assertTrue(x<=px<x+w and y<=py<y+h)
        self.assertTrue(886<=POT_POINT[0]<985 and 296<=POT_POINT[1]<344)

    def test_opponent_cards_and_panels_are_compact(self):
        for x,y,w,h,step in HOLE_CARDS[1:]:
            self.assertLess(w,70);self.assertLess(h,98);self.assertLess(step,w)
        for x,y,w,h in SEAT_PANELS[1:]:
            self.assertLess(w,250);self.assertLess(h,86)

    def test_chip_clusters_clear_cards_and_panels(self):
        regions=list(SEAT_PANELS)+[(x,y,w+step,h) for x,y,w,h,step in HOLE_CARDS]
        regions += [(416,350,532,140),(500,296,386,48),(405,494,510,50)]
        for x,y in BET_POINTS:
            for region in regions:
                self.assertFalse(overlaps((x,y-9,34,34),region),((x,y),region))
