import unittest
from room_table import RoomAuthority


class NPCPickerAuthorityTests(unittest.TestCase):
    def setUp(self):
        self.roster = [{'id': i, 'name': f'NPC {i}'} for i in range(8)]
        self.room = RoomAuthority('Host', roster=self.roster)
        self.room.join(1, 'Guest')

    def test_selection_updates_snapshot_and_preserves_guest(self):
        room = self.room
        revision = room.revision
        reserved = room.npcs[0]['id']
        self.assertTrue(room.choose_npc(2, reserved))
        self.assertEqual(room.revision, revision + 1)
        self.assertEqual(room.view(1)['seats'][2]['name'], f'NPC {reserved}')
        self.assertEqual(room.view(1)['seats'][1]['name'], 'Guest')
        self.assertEqual(len({n['id'] for n in room.npcs}), 5)
        room.leave(1)
        self.assertNotEqual(room.names[1], room.names[2])

    def test_reject_human_duplicate_and_active_game(self):
        room = self.room
        revision = room.revision
        self.assertFalse(room.choose_npc(1, room.npcs[0]['id']))
        self.assertFalse(room.choose_npc(2, room.npcs[2]['id']))
        self.assertEqual(room.revision, revision)
        room.game = object()
        self.assertFalse(room.choose_npc(2, room.npcs[1]['id']))
        self.assertFalse(room.choose_random_npc(2))
        self.assertFalse(room.shuffle_npc_seats())

    def test_random_and_shuffle_preserve_human(self):
        room = self.room
        self.assertTrue(room.choose_random_npc(2))
        self.assertTrue(room.shuffle_npc_seats())
        self.assertEqual(room.names[1], 'Guest')
        self.assertEqual(len({n['id'] for n in room.npcs}), 5)
        for i in range(2, 6):
            self.assertEqual(room.names[i], room.npcs[i-1]['name'])
