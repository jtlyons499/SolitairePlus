import unittest
import random
from solitaireplus.career import event_warp as w

class EventWarpTests(unittest.TestCase):
    def test_current_and_next(self):
        current = [{"day_number": 1, "title": "Poker Night"}, {"day_number": 2, "title": "Poker Night"}]
        build = lambda y,m: current
        available = lambda *args: True
        self.assertEqual(w.find_next("Poker Night", (2026,12,2), current, build, available), (2026,12,2,0))
        self.assertEqual(w.find_next("Poker Night", (2026,12,2), current, build, lambda k,y,m,e:y>2026), (2027,1,1,1))
    def test_completed_and_consumed(self):
        current = [{"day_number":1,"event_id":"poker_playoffs","completed":True}]
        self.assertIsNone(w.find_next("poker_playoffs", (2026,1,1), current, lambda y,m:current, lambda *a:True))
        current[0]["completed"] = False
        self.assertIsNone(w.find_next("poker_playoffs", (2026,1,1), current, lambda y,m:current, lambda *a:False))
    def test_advance(self):
        date = [(2026,1,1)]
        def advance(**kwargs):
            self.assertEqual(kwargs, {"completed":False,"save_after":False})
            y,m,d=date[0];date[0]=(y,m,d+1)
        self.assertEqual(w.advance_to((2026,1,4),lambda:date[0],advance),3)
        self.assertEqual(date[0],(2026,1,4))
    def test_stalled_calendar(self):
        with self.assertRaises(RuntimeError):
            w.advance_to((2026,1,2),lambda:(2026,1,1),lambda **kw:None)
