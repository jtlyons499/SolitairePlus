import unittest
import math
from solitaireplus.games.dead_mans_hand import levels
from solitaireplus.games.dead_mans_hand.team_spawns import grouped_spawns
from solitaireplus.games.dead_mans_hand.respawn_selection import candidates

class TeamSpawnTests(unittest.TestCase):
    def test_all_maps_and_uneven_teams(self):
        for level in levels.LEVELS:
            options = candidates(tuple(tuple(r) for r in level["map"]),tuple(level["player"]),.24)
            fallback = tuple((*c[:2],c[2][0]) for c in options[:6])
            for n in range(1,6):
                slots = {i:"red" if i<n else "blue" for i in range(6)}
                result = grouped_spawns(level,slots,fallback,.24)
                self.assertEqual(len(set(p[:2] for p in result)),6)
                self.assertTrue(all(p[:2] in {c[:2] for c in options} for p in result))
                self.assertNotEqual(result,fallback)
                for team in ("red","blue"):
                    pts=[result[i][:2] for i in slots if slots[i]==team]
                    self.assertLessEqual(max(math.dist(a,b) for a in pts for b in pts),6.)
    def test_sparse_slots_and_ffa(self):
        level=levels.LEVELS[0]
        options=candidates(tuple(tuple(r) for r in level["map"]),tuple(level["player"]),.24)
        fallback=tuple((*c[:2],c[2][0]) for c in options[:6])
        self.assertEqual(grouped_spawns(level,{0:"none",3:"none"},fallback,.24),fallback)
        result=grouped_spawns(level,{0:"red",3:"blue",5:"red"},fallback,.24)
        self.assertEqual(result[1],fallback[1])
        self.assertEqual(len({result[i][:2] for i in (0,3,5)}),3)
        self.assertLess(math.dist(result[0][:2],result[5][:2]),math.dist(result[0][:2],result[3][:2]))
