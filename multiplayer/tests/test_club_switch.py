import unittest
from unittest.mock import patch
from room_session import RoomTable
from test_club_live_holdem import Peer


class ClubSwitchTests(unittest.TestCase):
    def test_switch_all_modes_with_same_peer_and_reject_old_messages(self):
        hp, gp = Peer(), Peer()
        with patch('room_session.open_peer', side_effect=[hp, gp]):
            host = RoomTable('Host', True, None, mode='club')
            guest = RoomTable('Guest', False, None, code='ABC123', mode=None)
        hp.inbox.put({'type':'peer_joined','identity':1,'name':'Guest'})
        host.update(100)
        gp.inbox.put({'type':'joined','identity':1,'code':'ABC123'})
        guest.apply(host.view(1))
        for i, mode in enumerate(('holdem','score_four','blind_mans_bluff','roulette','holdem')):
            generation = i * 2
            self.assertTrue(host.select_club_game(mode, generation))
            old = host.view(1)
            guest.apply(old)
            self.assertEqual(guest.mode, mode)
            self.assertFalse(guest.return_to_club(generation+1, confirmed=True))
            self.assertFalse(host.return_to_club(generation+1))
            self.assertFalse(host.return_to_club(generation, confirmed=True))
            host.reward_hand = 5
            host.payout_history = [object()]
            self.assertTrue(host.return_to_club(generation+1, confirmed=True))
            host.update(101+i)
            lobby = [m for m in hp.sent if m.get('target') == 1 and m.get('mode') == 'club'][-1]
            guest.apply(lobby)
            guest.apply(old)
            self.assertEqual(guest.mode, 'club')
            self.assertEqual(guest.club_generation, generation+2)
            self.assertEqual(host.reward_hand, 0)
            self.assertEqual(host.payout_history, [])
            self.assertEqual(set(host.club.members), {0,1})
            self.assertIs(host.peer, hp)
            self.assertIs(guest.peer, gp)
            self.assertEqual(host.code, 'ABC123')
            self.assertFalse(host.club.act(1,'ready',0,0,generation+1))

    def test_earned_awards_and_chat_survive_return(self):
        peer = Peer()
        with patch('room_session.open_peer', return_value=peer):
            host = RoomTable('Host', True, None, mode='club')
        peer.inbox.put({'type':'peer_joined','identity':1,'name':'Guest'})
        host.update(100)
        self.assertTrue(host.select_club_game('holdem',0))
        host.awards[1] = [{'id':'previous:1','xp':5}]
        self.assertTrue(host.append_chat(0,'hello'))
        self.assertTrue(host.return_to_club(1,confirmed=True))
        self.assertEqual(host.view(1)['xp_awards'], [{'id':'previous:1','xp':5}])
        self.assertEqual(host.chat_messages[-1]['text'],'hello')
        self.assertTrue(host.select_club_game('holdem',2))
        self.assertEqual(host.view(1)['xp_awards'], [{'id':'previous:1','xp':5}])
        self.assertEqual(host.reward_hand,0)
