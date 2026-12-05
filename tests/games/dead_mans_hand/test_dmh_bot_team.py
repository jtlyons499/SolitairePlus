import unittest
import random
from types import SimpleNamespace
from solitaireplus.games.dead_mans_hand import bot_team
from solitaireplus.games.dead_mans_hand.bot_combat import BotCombat
from solitaireplus.games.dead_mans_hand.bot_tactics import BotTactics

class TeamTests(unittest.TestCase):
    def setUp(self):
        self.level = {"map": ("1111111111", "1........1", "1........1", "1........1", "1........1", "1111111111")}
        self.row = self.player(3.5,"red")
        self.ally = self.player(4.5,"red")
        self.enemy = self.player(6.5,"blue")
        self.players = {1:self.row,2:self.ally,3:self.enemy}
        self.combat = BotCombat(last_seen=(7.5,2.5,0.),seen_at=9.)
        self.bots = {2:SimpleNamespace(alive=True,generation=0,combat=self.combat)}
    def player(self,x,team):
        return dict(pose=dict(x=x,y=2.5,z=0.,angle=0.,pitch=0.),health=100,team=team,generation=0)
    def context(self,now=10.,visible=True):
        return bot_team.team_context(self.level,1,self.row,self.players,self.bots,now,lambda *a:visible)
    def test_visible_teammate_reports_only_observed_position(self):
        allies,report = self.context()
        self.assertEqual(allies,((4.5,2.5,0.),))
        self.assertEqual(report,(7.5,2.5,0.))
        self.enemy["pose"]["x"]=8.5
        self.assertEqual(self.context()[1],report)
    def test_stale_hidden_and_wrong_generation(self):
        self.assertIsNone(self.context(12.)[1])
        self.assertEqual(self.context(visible=False),((),None))
        self.bots[2].generation=1
        self.assertIsNone(self.context()[1])
    def test_ffa_isolation(self):
        self.row["team"]="none"
        self.assertEqual(self.context(),((),None))
        self.assertFalse(bot_team.teammate_blocks(self.level,1,self.row,self.players,self.row["pose"],lambda *a:True))
    def test_nearest_hit_and_dead_ally(self):
        check=lambda: bot_team.teammate_blocks(self.level,1,self.row,self.players,self.row["pose"],lambda *a:True)
        self.assertTrue(check())
        self.ally["pose"]["x"]=8.5
        self.assertFalse(check())
        self.ally["pose"]["x"]=4.5
        self.ally["health"]=0
        self.assertFalse(check())
    def test_spacing_and_support(self):
        here=(3.5,2.5,0.)
        allies=((4.5,2.5,0.),)
        goal=bot_team.support_goal(self.level,here,allies,None,.18,random.Random(1))
        self.assertLess(bot_team.spacing(goal,allies),bot_team.spacing(here,allies))
        tactics=BotTactics()
        report=(7.5,2.5,0.)
        combat=BotCombat()
        goal,changed=tactics.choose(self.level,self.row,combat,10.,.18,random.Random(1),lambda *a:True,allies=allies,report=report)
        self.assertEqual(goal,report)
        self.assertTrue(changed)
        self.assertIsNone(combat.last_seen)
        goal,_=tactics.choose(self.level,self.row,combat,12.,.18,random.Random(1),lambda *a:True)
        self.assertIsNone(goal)
