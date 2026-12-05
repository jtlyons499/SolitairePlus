import unittest
from unittest.mock import patch
from solitaireplus.career import acegames_screen as screen
from solitaireplus.games.silver_spring_rpg.menu_panel import RPGPanel


class AceGamesTests(unittest.TestCase):
    def setUp(self):
        self.page = screen.AceGamesPage()
        self.page.open()

    def test_library_registry(self):
        self.assertEqual(screen.GAMES[0].key, "silver_spring_rpg")
        self.assertEqual(len({game.key for game in screen.GAMES}), len(screen.GAMES))
        self.assertIs(screen.AceGamesPage.play, RPGPanel.play)

    def test_tab_navigation(self):
        self.assertIsNone(self.page.action_at((300, 170)))
        self.page.activate("Achievements")
        self.assertEqual(self.page.action_at((1000, 550)), "play")
        self.page.activate("Statistics")
        self.assertEqual(self.page.tab, "Library")
        self.page.open()
        self.assertEqual(self.page.tab, "Library")

    def test_play_delegation(self):
        with patch.object(self.page, "play") as play:
            self.page.activate(self.page.action_at((1000, 550)))
            play.assert_called_once_with()
            self.page.activate("Statistics")
            self.assertEqual(self.page.tab, "Library")
            play.assert_called_once_with()

    def test_hitboxes(self):
        self.assertIsNone(self.page.action_at(None))
        self.assertIsNone(self.page.action_at((0, 0)))
        self.assertEqual(self.page.action_at((600, 730)), "back")
        self.assertEqual(self.page.action_at((100, 170)), "Library")
        self.assertIsNone(self.page.action_at((1186, 550)))
