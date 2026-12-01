import unittest
from room_table import RoomAuthority
from room_protocol import ClientGame


class RoomBlindSetupTests(unittest.TestCase):
    def test_host_settings_and_guest_snapshot(self):
        room = RoomAuthority('Host')
        room.join(1, 'Guest')
        self.assertTrue(room.configure(stack=600000, small_blind=6000, interval=5, multiplier=1.5))
        lobby = room.view(1)
        self.assertEqual((lobby['starting_stack'], lobby['small_blind'], lobby['blind_interval']), (600000, 6000, 5))
        self.assertFalse(room.configure(stack=0, small_blind=1))
        self.assertEqual(room.small_blind, 6000)
        self.assertFalse(room.act(1, 'start', 0, room.revision))
        self.assertTrue(room.start())
        self.assertFalse(room.configure(interval=10))
        guest = ClientGame()
        guest.apply(room.view(1))
        self.assertEqual((guest.small_blind, guest.big_blind, guest.blind_interval, guest.blind_multiplier), (6000, 12000, 5, 1.5))
        self.assertEqual(guest.hands_until_blind_increase(), 5)

    def test_high_stakes_host_wager(self):
        room = RoomAuthority('Host')
        self.assertTrue(room.configure(stack=2000000, small_blind=6000))
        self.assertTrue(room.start())
        game = room.game
        # Force a legal player turn without advancing any real clocks.
        game.current_actor = 0
        self.assertTrue(room.act(0, 'bet_raise', 1500000, room.revision))
        self.assertEqual(game.player_round_bet, 1500000)
