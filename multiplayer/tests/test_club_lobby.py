import unittest
from club_lobby import ClubLobby
from club_session import ClubSession


class ClubLobbyTests(unittest.TestCase):
    def setUp(self):
        self.room = ClubSession('Host', None)
        self.room.join(1, 'Friend')
        self.lobby = ClubLobby()

    def sync(self, identity=0, code='ABC123'):
        self.lobby.sync(self.room.view(identity), identity, code)

    def test_host_selects_each_game_with_generation(self):
        self.sync()
        for mode in self.lobby.available:
            self.assertTrue(self.lobby.select(mode))
            self.assertEqual(self.lobby.configure_intent(), {'type': 'club_select', 'mode': mode, 'generation': 0})

    def test_guest_cannot_configure(self):
        self.sync(1)
        self.assertFalse(self.lobby.select('holdem'))
        self.assertIsNone(self.lobby.configure_intent())

    def test_capacity_change_invalidates_selection(self):
        self.sync()
        self.lobby.select('roulette')
        for i in range(2, 5):
            self.room.join(i, str(i))
        self.sync()
        self.assertEqual(self.lobby.available, ('holdem',))
        self.assertIsNone(self.lobby.configure_intent())
        self.assertFalse(self.lobby.select('roulette'))

    def test_selection_survives_same_lobby_update(self):
        self.sync()
        self.lobby.select('score_four')
        self.room.join(2, 'Third')
        self.sync()
        self.assertEqual(self.lobby.selected, 'score_four')

    def test_new_room_or_generation_resets_selection(self):
        self.sync()
        self.lobby.select('holdem')
        self.sync(code='XYZ123')
        self.assertIsNone(self.lobby.selected)
        self.lobby.select('holdem')
        snapshot = self.room.view(0)
        snapshot['generation'] = 2
        self.lobby.sync(snapshot, 0, 'XYZ123')
        self.assertIsNone(self.lobby.configure_intent())

    def test_guest_role_change_resets_selection(self):
        self.sync()
        self.lobby.select('holdem')
        self.sync(1)
        self.assertIsNone(self.lobby.selected)
        self.assertIsNone(self.lobby.configure_intent())

    def test_game_snapshot_is_not_a_lobby(self):
        with self.assertRaises(ValueError):
            self.lobby.sync({'type': 'state'}, 0, 'ABC123')
