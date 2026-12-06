import unittest
from npc_selection import eligible_npcs, select_npc, random_npc, shuffle_npcs


class NPCSelectionTests(unittest.TestCase):
    def setUp(self):
        self.roster = [{'id': i, 'name': f'NPC {i}'} for i in range(8)]
        self.npcs = self.roster[:5]
        self.humans = {0, 1}

    def test_search_and_exclusion(self):
        choices = eligible_npcs(self.roster, self.npcs, self.humans, 2, ' npc ')
        self.assertEqual({n['id'] for n in choices}, {0, 1, 5, 6, 7})
        self.assertEqual(eligible_npcs(self.roster, self.npcs, self.humans, 2, 'NPC 7'), [self.roster[7]])

    def test_select_unused(self):
        result = select_npc(self.roster, self.npcs, self.humans, 2, 7)
        self.assertEqual(result[1], self.roster[7])
        self.assertEqual(self.npcs[1], self.roster[1])

    def test_hidden_reserve_swaps(self):
        result = select_npc(self.roster, self.npcs, self.humans, 2, 0)
        self.assertEqual(result[:2], [self.roster[1], self.roster[0]])
        self.assertEqual(len({n['id'] for n in result}), 5)

    def test_invalid_seat_or_duplicate(self):
        for seat, npc_id in [(1, 7), (0, 7), (6, 7), (True, 7), (2, 3), (2, 99)]:
            self.assertIsNone(select_npc(self.roster, self.npcs, self.humans, seat, npc_id))

    def test_random_excludes_current_and_occupied(self):
        for _ in range(20):
            result = random_npc(self.roster, self.npcs, self.humans, 2)
            self.assertIn(result[1]['id'], {0, 5, 6, 7})
            self.assertEqual(len({n['id'] for n in result}), 5)

    def test_shuffle_unique(self):
        result = shuffle_npcs(self.roster, self.npcs, self.humans)
        self.assertEqual(len({n['id'] for n in result}), 5)
        self.assertIsNone(shuffle_npcs(self.roster, self.npcs, set(range(6))))
