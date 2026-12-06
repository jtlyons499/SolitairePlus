import unittest
from club_session import ClubSession
from club_transport import ClubLobbyAuthority

class ClubTransportTests(unittest.TestCase):
    def test_lobby_envelope_and_membership(self):
        session = ClubSession('Host', None)
        authority = ClubLobbyAuthority(session)
        self.assertTrue(authority.join(1, 'Guest'))
        message = authority.view(1)
        self.assertEqual(message['type'], 'lobby')
        self.assertEqual(message['mode'], 'club')
        self.assertTrue(message['club_room'])
        self.assertEqual(message['available_modes'], ['holdem', 'score_four', 'blind_mans_bluff', 'roulette'])
        self.assertEqual(message['generation'], 0)
        self.assertEqual(message['revision'], 1)
        self.assertEqual(len(message['members']), 2)
        authority.leave(1)
        self.assertEqual(authority.view(0)['revision'], 2)
        self.assertEqual(len(authority.connections), 1)

    def test_score_four_capacity(self):
        authority = ClubLobbyAuthority(ClubSession('Host', None))
        for identity in range(1, 5):
            authority.join(identity, str(identity))
        self.assertEqual(authority.view(0)['available_modes'], ['holdem'])
        authority.leave(4)
        self.assertEqual(authority.view(0)['available_modes'], ['holdem', 'score_four', 'blind_mans_bluff', 'roulette'])

    def test_duplicate_join_does_not_change_revision(self):
        authority = ClubLobbyAuthority(ClubSession('Host', None))
        authority.join(1, 'Guest')
        authority.join(1, 'Guest')
        self.assertEqual(authority.revision, 1)
