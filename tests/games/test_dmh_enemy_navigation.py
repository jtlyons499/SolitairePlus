import unittest
from types import SimpleNamespace
from solitaireplus.games.dead_mans_hand import enemy_navigation as nav, levels


class EnemyNavigationTests(unittest.TestCase):
    def setUp(self):
        self.level = {'map': ('11111111','1.6457.1','1......1','11111111')}

    def edge(self, a, b, speed=1.2):
        return nav.simulate(self.level,a,b,speed,.22,3.35,8.6)

    def test_walk_up_ramp(self):
        z=levels.support_height(self.level,2.5,1.5,.22,0)
        path=self.edge((1.5,1.5,0),(2.5,1.5,z))
        self.assertIsNotNone(path)
        self.assertAlmostEqual(path[-1][2],z)

    def test_jump_to_platform(self):
        path=self.edge((3.5,1.5,.36),(4.5,1.5,.68))
        self.assertIsNotNone(path)
        self.assertGreater(max(p[2] for p in path),.68)
        self.assertLessEqual(max(p[2] for p in path),.36+3.35**2/(2*8.6)+.001)

    def test_bridge_approach(self):
        for speed in (.58,.82,1.18,2.36):
            path=self.edge((4.5,1.5,.68),(5.5,1.5,levels.BRIDGE_TOP),speed)
            self.assertIsNotNone(path)
            self.assertAlmostEqual(path[-1][2],levels.BRIDGE_TOP)
            self.assertTrue(all(levels.bridge_body_clear(self.level,*p,.22) for p in path))

    def test_under_bridge_not_through_deck(self):
        self.assertIsNotNone(self.edge((5.5,2.5,0),(5.5,1.5,0)))
        self.assertIsNone(self.edge((5.5,2.5,0),(5.5,1.5,levels.BRIDGE_TOP)))

    def test_wall_is_not_walkable(self):
        self.assertIsNone(self.edge((1.5,1.5,0),(.5,1.5,0)))

    def test_route_around_wall(self):
        level={'map':('1111111','1.....1','1..1..1','1.....1','1111111')}
        paths=nav.route(level,(2.5,2.5,0),(4.5,2.5,0),1.2,.22,3.35,8.6,.7)
        self.assertTrue(paths)
        self.assertGreater(paths[-1][-1][0],3.5)
        self.assertTrue(all(levels.wall_at(level,x,y) is None for path in paths for x,y,z in path))

    def test_elevated_melee_and_slab(self):
        for player_z,enemy_z,expected in ((1.12,1.12,True),(1.12,0.,False)):
            hits=[]
            game=SimpleNamespace(level=self.level, player_x=5.6,player_y=1.5,player_z=player_z,
                ground_elevation=lambda:player_z, ENEMY_WAKE_DISTANCE=10,invisibility_timer=0,
                _apply_player_damage=hits.append)
            enemy=SimpleNamespace(x=5.3,y=1.5,z=enemy_z,attack_range=.7,attack_cooldown=0,
                damage=8,radius=.22,nav_edges=[],nav_retry=1.,nav_time=0.)
            nav.update(game,enemy,.04,1.2,3.35,8.6)
            self.assertEqual(bool(hits),expected)
