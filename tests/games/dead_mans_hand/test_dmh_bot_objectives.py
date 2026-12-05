import random
import unittest
from solitaireplus.games.dead_mans_hand import bot_objectives as o
from solitaireplus.games.dead_mans_hand.bot_combat import BotCombat
from solitaireplus.games.dead_mans_hand.room_bots import RoomBot

class ObjectiveTests(unittest.TestCase):
    def setUp(self):
        self.level={'map':('111111111','1.......1','1.......1','1.......1','111111111')}
        self.row={'pose':dict(x=2.5,y=2.5,z=0.,angle=0.),'health':100}
        self.combat=BotCombat()
    def choose(self,mode,hill=(5.5,2.5),tactical=None,allies=()):
        return o.choose(mode,hill,self.row,self.combat,10.,self.level,.18,tactical,allies)
    def test_hill_relocation_and_deathmatch(self):
        self.assertEqual(self.choose('koth'),((5.5,2.5,0.),True))
        self.assertEqual(self.choose('koth',(6.5,2.5)),((6.5,2.5,0.),True))
        self.assertEqual(self.choose('ffa',tactical=(3.,2.,0.)),((3.,2.,0.),False))
    def test_team_guard(self):
        goal,hold=self.choose('koth_team',allies=((5.5,2.5,0.),))
        self.assertTrue(hold)
        self.assertNotEqual(goal,(5.5,2.5,0.))
    def test_vulnerable_hill(self):
        self.row['health']=10
        self.combat.last_seen=(4.,2.,0.); self.combat.seen_at=9.
        self.assertEqual(self.choose('koth',tactical=(1.5,2.5,0.)),((1.5,2.5,0.),False))
        self.combat.seen_at=0.
        self.assertEqual(self.choose('koth'),((5.5,2.5,0.),True))
    def test_elimination_reload(self):
        self.combat.reload_at=11.
        self.assertEqual(self.choose('ffa_one'),((2.5,2.5,0.),True))
        self.combat.reload_at=0.
        self.assertEqual(self.choose('ffa_one'),(None,False))
    def test_hold_and_reset(self):
        bot=RoomBot(1,rng=random.Random(1)); bot.alive=True
        pose=self.row['pose']
        result=bot.movement_pose(self.level,pose,.1,2.,.18,destination=(2.5,2.5,0.),hold=True)
        self.assertEqual((result['x'],result['y']),(2.5,2.5))
        self.assertNotEqual(result['angle'],pose['angle'])
        bot.objective_destination=(2.5,2.5,0.)
        bot.clear_navigation(); self.assertIsNone(bot.objective_destination)
