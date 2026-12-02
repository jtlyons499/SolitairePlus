import unittest
from solitaireplus.games.dead_mans_hand import pvp


class SpriteTests(unittest.TestCase):
    def test_candidates_weapon_then_team_then_idle(self):
        self.assertEqual(pvp.dmh_sprite_candidates("red", "walk1", "pistol"),
                         ("red_pistol_walk1.png", "red_walk1.png", "red_pistol_idle.png", "red_idle.png"))

    def test_neutral_and_invalid_inputs(self):
        self.assertEqual(pvp.dmh_sprite_candidates("none", "idle", "unknown"), ("neutral_idle.png",))
        self.assertEqual(pvp.dmh_sprite_candidates("../bad", "../bad", "../bad"), ("neutral_idle.png",))

    def test_death_does_not_fall_back_to_standing_sprite(self):
        self.assertEqual(pvp.dmh_sprite_candidates("blue", "death", "pistol"),
                         ("blue_pistol_death.png", "blue_death.png"))

    def test_animation_priority(self):
        choose = pvp.dmh_animation_frame
        self.assertEqual(choose(True, 1, 1, True, 0), "death")
        self.assertEqual(choose(False, 1, 1, True, 0), "hurt")
        self.assertEqual(choose(False, 0, 1, True, 0), "fire")
        self.assertEqual(choose(False, 0, 0, True, 0), "walk1")
        self.assertEqual(choose(False, 0, 0, True, .2), "walk2")
        self.assertEqual(choose(False, 0, 0, False, .2), "idle")
