import unittest
from solitaireplus.games.dead_mans_hand import levels

SPEC = {4: ('Westworld', [('5', 8, 4, 2, 1), ('4', 3, 9, 2, 1), ('5', 13, 12, 2, 1), ('4', 17, 8, 1, 2)]), 6: ('Blackwater', [('5', 7, 5, 2, 1), ('4', 13, 5, 2, 1), ('5', 7, 10, 1, 2), ('4', 18, 12, 2, 1)]), 7: ('Armadillo', [('5', 3, 7, 1, 2), ('5', 18, 7, 1, 2), ('4', 9, 9, 2, 1), ('4', 17, 14, 2, 1)])}

class AdditionalArenaExpansionTests(unittest.TestCase):
    def test_cover_tiles(self):
        for index, (name, blocks) in SPEC.items():
            level = levels.LEVELS[index]
            self.assertEqual(level['name'], name)
            for material, x, y, w, h in blocks:
                for yy in range(y,y+h):
                    for xx in range(x,x+w):
                        self.assertEqual(levels.wall_at(level,xx+.5,yy+.5),material)
                        self.assertEqual(levels.height_at(level,xx+.5,yy+.5), .36 if material=='4' else .68)
    def test_connected_floor_and_spawns(self):
        for index in SPEC:
            level=levels.LEVELS[index]
            floor=levels._reachable_floor(level['map'],level['player'])
            self.assertEqual(floor,{(x,y) for y,row in enumerate(level['map']) for x,t in enumerate(row) if t=='.'})
            for _,x,y in level['enemies']:
                self.assertIn((int(x),int(y)),floor)
        self.assertEqual(levels.validate_levels(),[])
    def test_cover_physics(self):
        for index, (_,blocks) in SPEC.items():
            level=levels.LEVELS[index]
            for material,x,y,w,h in blocks:
                cx,cy=x+.5,y+.5
                height=.36 if material=='4' else .68
                self.assertEqual(levels.support_height(level,cx,cy,.18),height)
                self.assertFalse(levels.shot_line_clear(level,cx,cy,cx,cy,.25,.25))
                self.assertTrue(levels.shot_line_clear(level,cx,cy,cx,cy,.8,.8))
