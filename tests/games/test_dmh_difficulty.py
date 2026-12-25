import unittest
from types import SimpleNamespace
from solitaireplus.games.dead_mans_hand import difficulty
from solitaireplus.career import poker_playoffs

class DMHDifficultyTests(unittest.TestCase):
    def test_presets(self):
        self.assertEqual(difficulty.PRESETS["Easy"], (1.,1.,1.,1.,1000,3000))
        self.assertEqual(difficulty.PRESETS["Medium"], (.85,1.25,1.,1.,1500,4000))
        self.assertEqual(difficulty.PRESETS["Hard"], (.8,1.5,1.5,.75,5000,15000))
        self.assertEqual(difficulty.PRESETS["Nightmare"], (.8,2.,2.,.5,15000,50000))
    def test_magazines(self):
        game=SimpleNamespace(singleplayer_difficulty="Nightmare")
        self.assertEqual([difficulty.magazine(game,n) for n in (1,5,8,30)], [1,2,4,15])
        self.assertEqual(difficulty.magazine(SimpleNamespace(),30),30)
    def test_rewards(self):
        for name, loss, win in [("Easy",1000,3000),("Medium",1500,4000),("Hard",5000,15000),("Nightmare",15000,50000)]:
            self.assertEqual(difficulty.payout(name,False),-loss)
            self.assertEqual(difficulty.payout(name,True),win)
    def test_hand_limits(self):
        self.assertEqual([poker_playoffs.hand_limits(r) for r in range(1,9)],[(15,25)]*2+[(20,35)]*4+[(35,50)]*2)
