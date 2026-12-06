import random
import tempfile
import unittest
from fractions import Fraction
from party_authority import ScoreFourAuthority, _score_four_example, _bonus_numbers
from mp_profile import MultiplayerProfile
from solitaireplus.games.cards.score_four import check_solution, BONUS_TARGETS

class StreamlinedTests(unittest.TestCase):
    def test_host_target_and_validation(self):
        a = ScoreFourAuthority('Host', random.Random(7))
        a.join(1, 'Guest')
        for invalid in (True, '12', 25, None):
            self.assertFalse(a.act(0, 'target', invalid, a.revision))
        self.assertFalse(a.act(1, 'target', 12, a.revision))
        self.assertTrue(a.act(0, 'target', 12, a.revision))
        self.assertEqual(a.view(1)['target'], 12)
        self.assertTrue(a.act(0, 'start', 0, a.revision))
        self.assertFalse(a.act(0, 'target', 24, a.revision))
        a.numbers = [1,1,3,4]
        steps = [[0,'*',1],[1,'*',2],[2,'*',3]]
        self.assertFalse(check_solution(a.numbers, steps))
        self.assertTrue(check_solution(a.numbers, steps, 12))
        self.assertNotIn('round_solution', a.view(1))
        self.assertTrue(a.act(1, 'solved', {'steps':steps}, a.revision))
        self.assertEqual(eval(a.view(0)['round_solution'], {'__builtins__':{} }),12)

    def test_bonus_deals(self):
        rng = random.Random(23)
        for target in BONUS_TARGETS:
            previous=[]
            for _ in range(12):
                numbers = _bonus_numbers(rng,target,previous)
                self.assertNotEqual(sorted(numbers),sorted(previous))
                self.assertTrue(all(1<=n<=10 for n in numbers))
                self.assertIsNotNone(_score_four_example(numbers,target))
                previous=numbers

    def test_npc_reveal_all_targets(self):
        for target in BONUS_TARGETS:
            a=ScoreFourAuthority('Host',random.Random(7))
            self.assertTrue(a.act(0,'npc_toggle',{'seat':1},a.revision))
            self.assertTrue(a.act(0,'target',target,a.revision))
            self.assertTrue(a.act(0,'start',0,a.revision))
            a.update(max(a.npc_deadlines.values()))
            self.assertEqual(a.round_winner,1)
            self.assertIsNotNone(a.view(0)['round_solution'])

    def test_all_cosmetics_at_level_one(self):
        with tempfile.TemporaryDirectory() as directory:
            p=MultiplayerProfile(directory=directory)
            self.assertEqual(p.level,1)
            for category, catalog in p.catalog.items():
                self.assertEqual(p.unlocked(category),list(catalog))
                for key in catalog:
                    self.assertTrue(p.select(category,key))
                self.assertFalse(p.select(category,'not-a-real-cosmetic'))
            q=MultiplayerProfile(directory=directory)
            self.assertEqual(q.data['selected'],p.data['selected'])
            self.assertEqual(q.data['xp'],0)
