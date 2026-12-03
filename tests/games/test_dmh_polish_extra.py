import unittest
from types import SimpleNamespace
from solitaireplus.games.dead_mans_hand import difficulty
from solitaireplus.career import event_warp

class DMHPolishTests(unittest.TestCase):
    def test_weather_distribution(self):
        from collections import Counter
        self.assertEqual(Counter(difficulty.choose_weather((i+.5)/1000) for i in range(1000)),
                         {"clear":500,"rain":200,"snow":200,"fog":100})
    def test_weather_boundaries(self):
        self.assertEqual([difficulty.choose_weather(x) for x in (0,.5,.7,.9)],
                         ["clear","rain","snow","fog"])
        for bad in (-.1,1):
            with self.assertRaises(ValueError): difficulty.choose_weather(bad)
    def test_difficulty(self):
        self.assertEqual(difficulty.PRESETS["Medium"][1],1.25)
        self.assertEqual(difficulty.PRESETS["Hard"][1:4],(1.5,1.5,.75))
        self.assertEqual(difficulty.PRESETS["Nightmare"][1],2.)
        self.assertEqual(difficulty.magazine(SimpleNamespace(singleplayer_difficulty="Hard"),30),22)
    def test_warp_match(self):
        entry={"challenge_id":"dead_mans_hand","day_number":28}
        self.assertTrue(event_warp.matches(entry,"dead_mans_hand"))
        self.assertFalse(event_warp.matches(dict(entry,completed=True),"dead_mans_hand"))
        self.assertIn(("dead_mans_hand","Dead Man's Hand"),event_warp.EVENTS)
