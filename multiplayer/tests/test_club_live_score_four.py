import unittest
from unittest.mock import patch
from room_session import RoomTable
from test_club_live_holdem import Peer


class LiveClubScoreFourTests(unittest.TestCase):
    def test_host_and_guest_keep_connection_and_generation(self):
        hp, gp = Peer(), Peer()
        with patch('room_session.open_peer', side_effect=[hp, gp]):
            host = RoomTable('Host', True, None, mode='club')
            guest = RoomTable('Guest', False, None, code='ABC123', mode=None)
        hp.inbox.put({'type':'peer_joined','identity':1,'name':'Guest'})
        host.update(100)
        gp.inbox.put({'type':'joined','identity':1,'code':'ABC123'})
        lobby = host.view(1)
        gp.inbox.put(lobby)
        guest.update(100)
        self.assertIn('score_four', lobby['available_modes'])
        self.assertTrue(host.select_club_game('score_four', 0))
        self.assertEqual(host.mode, 'score_four')
        self.assertEqual(set(host.authority.connections), {0,1})
        gp.inbox.put(host.view(1))
        guest.update(101)
        self.assertEqual(guest.mode, 'score_four')
        self.assertEqual(guest.club_generation, 1)
        self.assertEqual(guest.message['type'], 'lobby')
        gp.inbox.put(lobby)
        guest.update(102)
        self.assertEqual(guest.mode, 'score_four')
        self.assertTrue(host.act('start'))
        host.update(103)
        gp.inbox.put(host.view(1))
        guest.update(103)
        self.assertEqual(guest.message['type'], 'party_state')
        self.assertEqual(guest.message['phase'], 'round')
        self.assertEqual(guest.message['numbers'], host.message['numbers'])
        self.assertNotIn('round_solution', guest.message)
        self.assertEqual(guest.message['generation'], 1)
        self.assertIs(host.peer, hp)
        self.assertIs(guest.peer, gp)
        self.assertEqual(host.code, guest.code)
        revision = host.authority.revision
        hp.inbox.put({'type':'action','sender':1,'action':'solved','amount':{},'revision':revision,'generation':0})
        host.update(104)
        self.assertEqual(host.authority.revision, revision)
        self.assertTrue(any(m.get('type') == 'ack' and m.get('ok') is False for m in hp.sent))

    def test_capacity_blocks_score_four_without_losing_room(self):
        peer = Peer()
        with patch('room_session.open_peer', return_value=peer):
            host = RoomTable('Host', True, None, mode='club')
        for identity in range(1,5):
            peer.inbox.put({'type':'peer_joined','identity':identity,'name':f'Guest {identity}'})
        host.update(100)
        self.assertEqual(host.message['available_modes'], ['holdem'])
        self.assertFalse(host.select_club_game('score_four', 0))
        self.assertEqual(host.mode, 'club')
        self.assertEqual(len(host.club.members), 5)
        self.assertIs(host.peer, peer)
