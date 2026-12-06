import queue
import unittest
from unittest.mock import patch
from room_session import RoomTable

class Peer:
    def __init__(self):
        self.inbox = queue.Queue()
        self.code = 'ABC123'
        self.sent = []
    def send(self, message):
        self.sent.append(dict(message))
        return True
    def close(self):
        pass

class LiveClubTests(unittest.TestCase):
    def test_lobby_to_holdem_keeps_peer_and_rejects_stale_action(self):
        peer = Peer()
        with patch('room_session.open_peer', return_value=peer):
            table = RoomTable('Host', True, None, mode='club')
        peer.inbox.put({'type':'peer_joined','identity':1,'name':'Guest'})
        table.update(100)
        self.assertEqual(table.message['mode'], 'club')
        self.assertEqual(table.message['available_modes'], ['holdem', 'score_four', 'blind_mans_bluff', 'roulette'])
        self.assertTrue(table.select_club_game('holdem', 0))
        self.assertIs(table.peer, peer)
        self.assertEqual(table.code, 'ABC123')
        self.assertEqual(table.mode, 'holdem')
        self.assertEqual(table.message['generation'], 1)
        self.assertEqual(set(table.authority.connections), {0, 1})
        table.update(101)
        guest = [m for m in peer.sent if m.get('target') == 1 and m.get('mode') == 'holdem'][-1]
        self.assertEqual(guest['generation'], 1)
        revision = table.authority.revision
        peer.inbox.put({'type':'action','sender':1,'action':'ready','revision':revision,'generation':0})
        table.update(102)
        self.assertTrue(any(m.get('type') == 'ack' and m.get('ok') is False for m in peer.sent))
        self.assertEqual(table.authority.revision, revision)
        self.assertTrue(table.act('start'))
        table.update(103)
        self.assertIsNotNone(table.authority.game)
        self.assertIs(table.peer, peer)

    def test_guest_applies_lobby_then_holdem_without_reconnecting(self):
        host_peer, guest_peer = Peer(), Peer()
        with patch('room_session.open_peer', side_effect=[host_peer,guest_peer]):
            host = RoomTable('Host', True, None, mode='club')
            guest = RoomTable('Guest', False, None, code='ABC123', mode=None)
        host_peer.inbox.put({'type':'peer_joined','identity':1,'name':'Guest'})
        host.update(100)
        guest_peer.inbox.put({'type':'joined','identity':1,'code':'ABC123'})
        lobby = host.view(1)
        guest_peer.inbox.put(lobby)
        guest.update(100)
        self.assertEqual(guest.mode, 'club')
        self.assertTrue(host.select_club_game('holdem', 0))
        guest_peer.inbox.put(host.view(1))
        guest.update(101)
        self.assertEqual(guest.mode, 'holdem')
        self.assertEqual(guest.club_generation, 1)
        guest_peer.inbox.put(lobby)
        guest.update(102)
        self.assertEqual(guest.mode, 'holdem')
        self.assertIs(guest.peer, guest_peer)
