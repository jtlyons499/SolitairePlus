import unittest
from types import SimpleNamespace
from room_banter import RoomBanter

class FixedRandom:
    def choices(self, population, **kwargs): return [population[0]]
    def random(self): return 0

class Pool:
    def choose(self, trigger, npc, speaker, rng): return trigger + ':' + speaker

class RoomBanterTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.g = SimpleNamespace(hand_number=1, hand_complete=False, winner_indexes=[],
            hand_history=SimpleNamespace(get_current_hand_events=lambda hand:list(self.events)),
            npcs=[{'name':'Guest'},{'name':'NPC A'},{'name':'NPC B'}], npc_busted=[False]*3,
            hand_seat_indexes=[0,1,2,3])
        self.a = SimpleNamespace(game=self.g, humans={0:0,9:1}, names=['Host','Guest','NPC A','NPC B'])
        self.b = RoomBanter(Pool(),FixedRandom())
    def event(self, actor=0): self.events.append({'type':'raise','actor_index':actor})
    def test_human_never_speaks_and_event_not_repeated(self):
        self.event(); self.assertEqual(self.b.poll(self.a,0), [('NPC A','raise:Host')])
        self.assertEqual(self.b.poll(self.a,3000), [])
    def test_cooldown_and_hand_limit(self):
        self.event(); self.b.poll(self.a,0); self.event()
        self.assertEqual(self.b.poll(self.a,100),[])
        self.event(); self.assertEqual(self.b.poll(self.a,3000),[])
        self.events.append({'type':'call','actor_index':0})
        self.assertTrue(self.b.poll(self.a,5000)); self.event()
        self.assertEqual(self.b.poll(self.a,11000),[])
        self.g.hand_number=2; self.events.clear(); self.event()
        self.assertTrue(self.b.poll(self.a,31000))
    def test_showdown_once(self):
        self.g.hand_complete=True; self.g.winner_indexes=[1]
        self.assertEqual(self.b.poll(self.a,0),[('NPC A','showdown:Guest')])
        self.assertEqual(self.b.poll(self.a,5000),[])
    def test_no_eligible_npcs(self):
        self.a.humans.update({10:2,11:3}); self.event()
        self.assertEqual(self.b.poll(self.a,0),[])
    def test_excludes_busted_and_resting(self):
        self.g.npc_busted[1]=True; self.g.hand_seat_indexes=[0,1,2]; self.event()
        self.assertEqual(self.b.poll(self.a,0),[])
