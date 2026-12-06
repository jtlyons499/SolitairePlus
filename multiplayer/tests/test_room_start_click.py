"""Regression coverage for the actual host Start Table click path."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import pygame
from room_session import RoomTable
from room_view import RoomView
from npc_picker import NPCPicker
from solitaireplus.games.poker.holdem_ui_options import HoldemSetup


class StartTableClickTests(unittest.TestCase):
    def make_lobby(self, guest=False):
        with patch("room_session.open_peer", return_value=SimpleNamespace(code="TEST")):
            table = RoomTable("Host", True, "unused")
        if guest:
            table.authority.join(1, "Guest")
        table.apply(table.view(0))
        view = RoomView.__new__(RoomView)
        view.quick_open = False
        view.npc_picker = NPCPicker()
        view.setup = HoldemSetup(multiplayer=True)
        view.setup.buy_in = "600000"
        view.setup.blind = "6000"
        view.setup.interval = 5
        view.setup.multiplier = 1.5
        view.details = False
        view.active_tab = "log"
        view.dragging = False
        view.slider = None
        view.editing = False
        view.buttons = [(pygame.Rect(860, 665, 260, 40), "start")]
        return table, view

    def click_start(self, table, view):
        mouse = (990, 685)
        event = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=mouse)
        self.assertTrue(view.event(event, mouse, table))

    def test_start_with_npcs(self):
        table, view = self.make_lobby()
        self.click_start(table, view)
        self.assertIsNotNone(table.authority.game)
        self.assertEqual(table.authority.humans, {0: 0})
        self.assertEqual(table.authority.starting_stack, 600000)
        self.assertEqual(table.authority.game.small_blind, 6000)
        self.assertEqual(table.authority.game.blind_interval, 5)
        self.assertEqual(table.authority.game.blind_multiplier, 1.5)
        self.assertEqual(table.last_sent, -1)

    def test_start_with_connected_guest(self):
        table, view = self.make_lobby(guest=True)
        self.click_start(table, view)
        self.assertIsNotNone(table.authority.game)
        self.assertIn(1, table.authority.humans)
        self.assertEqual(table.view(1)["type"], "state")
        self.assertEqual(table.view(1)["small_blind"], 6000)

    def test_invalid_settings_do_not_start(self):
        table, view = self.make_lobby()
        view.setup.buy_in = "0"
        before = table.authority.revision
        self.click_start(table, view)
        self.assertIsNone(table.authority.game)
        self.assertEqual(table.authority.revision, before)
        self.assertTrue(view.setup.error)
