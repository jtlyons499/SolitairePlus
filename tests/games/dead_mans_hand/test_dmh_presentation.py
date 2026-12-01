"""Presentation layout and objective labels; no connection required."""
import unittest
import pygame
from solitaireplus.games.dead_mans_hand import pvp


class PresentationTests(unittest.TestCase):
    def test_layout_inside_canvas(self):
        layout=pvp.dmh_room_layout(); canvas=pygame.Rect(0,0,1366,768)
        for key in ("players","arena","settings","preview","prev","next","start"):
            self.assertTrue(canvas.contains(layout[key]),key)
        for row in layout["rows"]:
            self.assertTrue(layout["players"].contains(row))
        for option in layout["options"].values():
            self.assertTrue(layout["settings"].contains(option))
        buttons=[*layout["rows"],*layout["options"].values(),layout["prev"],layout["next"],layout["start"]]
        for i,a in enumerate(buttons):
            for b in buttons[i+1:]: self.assertFalse(a.colliderect(b),(a,b))

    def test_objective_labels(self):
        row={"score":7,"round_wins":2,"hill_points":19}
        for mode,expected in (("ffa",7),("tdm",7),("ffa_one",2),("tdm_one",2),("koth",19),("koth_team",19)):
            self.assertEqual(pvp.dmh_objective_stat(mode,row),expected)
            self.assertTrue(pvp.dmh_objective_label(mode))
