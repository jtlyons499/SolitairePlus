import random
import unittest
from solitaireplus.games.dead_mans_hand.bot_elimination_search import EliminationSearch
from solitaireplus.games.dead_mans_hand.bot_combat import BotCombat
from solitaireplus.games.dead_mans_hand.room_bots import RoomBot

class EliminationSearchTests(unittest.TestCase):
    def setUp(self):
        self.level={"map":("1"*16,)+("1"+"."*14+"1",)*8+("1"*16,)}
        self.row={"pose":dict(x=2.5,y=2.5,z=0.),"health":100}
        self.state=EliminationSearch()
        self.combat=BotCombat()
        self.rng=random.Random(3)
    def choose(self, now, mode="tdm_one", tactical=(3.5,2.5,0.), hold=True):
        return self.state.choose(mode,self.level,self.row,self.combat,now,.18,self.rng,tactical,hold,((3.5,2.5,0.),))
    def test_quiet_round_overrides_grouping(self):
        self.assertEqual(self.choose(100),((3.5,2.5,0.),True))
        goal,hold=self.choose(111)
        self.assertFalse(hold)
        self.assertNotEqual(goal,(3.5,2.5,0.))
        self.assertEqual(self.choose(112),(goal,False))
    def test_contact_restores_tactics(self):
        self.choose(100); self.choose(120)
        self.combat.seen_at=121.; self.combat.visible=True
        self.assertEqual(self.choose(121),((3.5,2.5,0.),True))
        self.assertIsNone(self.state.goal)
    def test_goal_changes_after_arrival(self):
        self.choose(100); goal,_=self.choose(140)
        self.row["pose"]=dict(zip(("x","y","z"),goal))
        new,hold=self.choose(141)
        self.assertNotEqual(new,goal); self.assertFalse(hold)
    def test_other_modes_unchanged(self):
        for mode in ("ffa","tdm","koth","koth_team"):
            self.assertEqual(self.choose(200,mode),((3.5,2.5,0.),True))
        self.assertIsNone(self.state.started)
    def test_reload_and_round_reset(self):
        self.choose(100); self.combat.reload_at=150
        self.assertEqual(self.choose(111),((3.5,2.5,0.),True))
        self.assertFalse(self.choose(125)[1])
        bot=RoomBot(1); bot.elimination_search=self.state; bot.clear_navigation()
        self.assertIsNone(bot.elimination_search.started)
        self.assertFalse(bot.elimination_search.visited)
    def test_expired_goal_rotates(self):
        self.choose(100); goal,_=self.choose(140)
        new,_=self.choose(153)
        self.assertNotEqual(new,goal)
