import unittest
from unittest.mock import patch
from room_session import RoomTable
from test_club_live_holdem import Peer


class LiveClubPartyTests(unittest.TestCase):
    def test_bluff_and_roulette_keep_connection_and_recipient_views(self):
        for mode in ('blind_mans_bluff', 'roulette'):
            with self.subTest(mode=mode):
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
                self.assertIn(mode, lobby['available_modes'])
                self.assertTrue(host.select_club_game(mode, 0))
                gp.inbox.put(host.view(1))
                guest.update(101)
                self.assertEqual(guest.mode, mode)
                self.assertEqual(guest.club_generation, 1)
                self.assertEqual(set(host.authority.connections), {0, 1})
                self.assertTrue(host.act('start'))
                host.update(102)
                gp.inbox.put(host.view(1))
                guest.update(102)
                self.assertEqual(guest.message['type'], 'party_state')
                self.assertEqual(guest.message['phase'], 'betting')
                self.assertEqual(guest.message['generation'], 1)
                self.assertIs(host.peer, hp)
                self.assertIs(guest.peer, gp)
                self.assertEqual(host.code, guest.code)
                if mode == 'blind_mans_bluff':
                    self.assertIsNone(guest.message['cards'][1])
                    self.assertIsNone(host.message['cards'][0])
                    self.assertIsNotNone(guest.message['cards'][0])
                    self.assertIsNotNone(host.message['cards'][1])
                else:
                    self.assertTrue(guest.act('bet', {'type':'color','value':'red','amount':10}))
                    action = dict(gp.sent[-1], sender=1)
                    self.assertEqual(action['generation'], 1)
                    hp.inbox.put(action)
                    host.update(103)
                    self.assertTrue(any(m.get('type') == 'ack' and m.get('ok') is True for m in hp.sent))
                revision = host.authority.revision
                hp.inbox.put({'type':'action','sender':1,'action':'fold','amount':0,'revision':revision,'generation':0})
                host.update(104)
                self.assertTrue(any(m.get('type') == 'ack' and m.get('ok') is False and m.get('generation') == 0 for m in hp.sent))

    def test_four_seat_modes_blocked_with_five_humans(self):
        peer = Peer()
        with patch('room_session.open_peer', return_value=peer):
            host = RoomTable('Host', True, None, mode='club')
        for identity in range(1,5):
            peer.inbox.put({'type':'peer_joined','identity':identity,'name':str(identity)})
        host.update(100)
        self.assertEqual(host.message['available_modes'], ['holdem'])
        for mode in ('blind_mans_bluff','roulette'):
            self.assertFalse(host.select_club_game(mode, 0))
        self.assertEqual(host.mode, 'club')
        self.assertEqual(len(host.club.members), 5)
        self.assertIs(host.peer, peer)
