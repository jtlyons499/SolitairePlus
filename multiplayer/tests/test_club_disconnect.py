"""Persistent room departures and capacity rejection through the relay envelopes."""
import unittest
from unittest.mock import patch
from room_session import RoomTable
from test_club_live_holdem import Peer


class ClubDisconnectTests(unittest.TestCase):
    def make_host(self):
        peer = Peer()
        with patch('room_session.open_peer', return_value=peer):
            host = RoomTable('Host', True, None, mode='club')
        return host, peer

    def join(self, host, peer, identity):
        peer.inbox.put({'type':'peer_joined','identity':identity,'name':f'Guest {identity}'})
        host.update(100)

    def test_full_game_rejects_extra_guest_without_removing_members(self):
        host, peer = self.make_host()
        for identity in (1, 2, 3):
            self.join(host, peer, identity)
        self.assertTrue(host.select_club_game('score_four', 0))
        self.join(host, peer, 4)
        rejection = [m for m in peer.sent if m.get('club_join_rejected')]
        self.assertEqual(len(rejection), 1)
        self.assertEqual(rejection[0]['target'], 4)
        self.assertEqual(set(host.club.members), {0,1,2,3})
        self.assertEqual(set(host.authority.connections), {0,1,2,3})
        self.assertFalse(any(m.get('target') == 4 and m['type'] != 'ack' for m in peer.sent))
        seq = host.leave_notice_seq
        peer.inbox.put({'type':'peer_left','identity':4})
        host.update(110)
        self.assertEqual(host.leave_notice_seq, seq)
        self.assertTrue(host.return_to_club(1, confirmed=True))
        self.join(host, peer, 5)
        self.assertEqual(set(host.club.members), {0,1,2,3,5})
        self.assertEqual(host.message['available_modes'], ['holdem'])
        self.assertEqual(host.code, 'ABC123')

    def test_rejected_guest_closes_and_keeps_explanation(self):
        peer = Peer()
        with patch('room_session.open_peer', return_value=peer):
            guest = RoomTable('Guest', False, None, code='ABC123')
        guest.pending = True
        peer.inbox.put({'type':'ack','club_join_rejected':True})
        peer.inbox.put({'type':'disconnected','text':'Disconnected'})
        with patch.object(peer, 'close') as close:
            guest.update(100)
            guest.update(110)
            close.assert_called_once()
        self.assertTrue(guest.failed)
        self.assertFalse(guest.pending)
        self.assertIn('full', guest.status)
        self.assertFalse(guest.act('ready'))

    def test_departure_cleans_profiles_and_preserves_other_members(self):
        host, peer = self.make_host()
        self.join(host, peer, 1)
        self.join(host, peer, 2)
        self.assertTrue(host.select_club_game('holdem', 0))
        host.public_profiles[1] = {'name':'Guest 1'}
        guest_peer = Peer()
        with patch('room_session.open_peer', return_value=guest_peer):
            guest = RoomTable('Guest 2', False, None, code='ABC123')
        guest.apply(host.view(2))
        guest.public_profiles[1] = {'name':'Guest 1'}
        peer.inbox.put({'type':'peer_left','identity':1})
        host.update(110)
        self.assertNotIn(1, host.public_profiles)
        notice = [m for m in peer.sent if m.get('left_identity') == 1][-1]
        guest_peer.inbox.put(notice)
        guest.update(110)
        self.assertNotIn(1, guest.public_profiles)
        self.assertEqual(set(host.club.members), {0,2})
        self.assertTrue(host.return_to_club(1, confirmed=True))
        self.assertEqual(set(host.club.members), {0,2})
        self.assertIs(host.peer, peer)

    def test_host_disconnect_freezes_guest_and_ignores_late_state(self):
        host, peer = self.make_host()
        self.join(host, peer, 1)
        guest_peer = Peer()
        with patch('room_session.open_peer', return_value=guest_peer):
            guest = RoomTable('Guest', False, None, code='ABC123')
        guest.apply(host.view(1))
        guest.pending = True
        guest_peer.inbox.put({'type':'disconnected','text':'Host disconnected. Room closed.'})
        self.assertTrue(host.select_club_game('holdem', 0))
        guest_peer.inbox.put(host.view(1))
        guest.update(100)
        guest.update(110)
        self.assertTrue(guest.failed)
        self.assertFalse(guest.pending)
        self.assertEqual(guest.mode, 'club')
        self.assertIn('Host disconnected', guest.status)
        self.assertFalse(guest.act('ready'))
