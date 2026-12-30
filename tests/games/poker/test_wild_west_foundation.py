import unittest
from solitaireplus.games.poker.wild_west import create_session, MODE_ID


class WildWestFoundationTests(unittest.TestCase):
    def test_unique_mode(self):
        self.assertEqual(MODE_ID, "wild_west_holdem")

    def test_meters_clamp(self):
        session = create_session("player", ["a", "b"])
        player = session.participants["player"]
        player.adjust_mistakes(150)
        player.adjust_trust(-500)
        player.adjust_distrust("a", 500)
        session.adjust_tension(500)
        self.assertEqual((player.mistakes, player.trust, player.distrust["a"], session.tension), (100, 0, 100, 100))

    def test_last_survivor(self):
        session = create_session("player", ["a", "b"])
        self.assertIsNone(session.eliminate("a"))
        self.assertEqual(session.eliminate("b"), "player")
        self.assertTrue(session.finished)

    def test_no_career_side_effects(self):
        session = create_session("player", ["a"])
        self.assertEqual(session.participants["player"].mistakes, 0)

if __name__ == "__main__":
    unittest.main()
