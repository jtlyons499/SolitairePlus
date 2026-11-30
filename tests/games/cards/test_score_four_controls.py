"""Regression: Score-Four hit boxes must match the rectangles drawn by its UI.

The screen's draw code dynamically writes button rects into score_four_namespace().
After the restructure they were accidentally written into app.state while
mouse handling still read the screen module's old hard-coded positions.
"""
import time
import unittest
from collections import ChainMap
from unittest.mock import patch

import pygame
from solitaireplus.app import state
from solitaireplus.games.cards import score_four_screen as screen
from solitaireplus.games.cards import score_four_ui as ui


class ScoreFourControlsTests(unittest.TestCase):
    def setUp(self):
        # The real game namespace imports and converts images. The headless CI
        # worker has no display surface; test only the namespace layering.
        self._namespace_patch = patch.object(
            screen.game_globals, 'game_namespace',
            side_effect=lambda: ChainMap(vars(state)),
        )
        self._namespace_patch.start()
        self.addCleanup(self._namespace_patch.stop)
        self.game = screen.ScoreFourGame()
        self.old_game = screen.score_four_game
        self.old_mouse = getattr(state, 'menu_mouse_pos', None)
        self.old_game_mouse = getattr(state, 'game_mouse_pos', None)
        self.old_mode = getattr(state, 'current_game_mode', None)
        self.old_numbers = screen.score_four_number_rects
        self.old_operators = screen.score_four_operator_rects
        screen.score_four_game = self.game
        screen.score_four_number_rects = []
        screen.score_four_operator_rects = {}
        state.current_game_mode = 'career'

    def tearDown(self):
        screen.score_four_game = self.old_game
        screen.score_four_number_rects = self.old_numbers
        screen.score_four_operator_rects = self.old_operators
        state.menu_mouse_pos = self.old_mouse
        state.game_mouse_pos = self.old_game_mouse
        state.current_game_mode = self.old_mode

    def click(self, rect):
        state.menu_mouse_pos = rect.center
        state.game_mouse_pos = rect.center
        event = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1)
        with patch.object(ui, 'play_control_sound'):
            screen.loop_event_score_four(event)

    def test_rendered_controls_update_screen_hit_boxes(self):
        namespace = screen.score_four_namespace()
        controls = ('score_four_undo_rect', 'score_four_reset_rect',
                    'score_four_hint_rect', 'score_four_exit_rect',
                    'score_four_complete_rect', 'score_four_match_continue_rect')
        prior = {name: vars(screen).get(name) for name in controls}
        existed = {name: name in vars(screen) for name in controls}
        try:
            for n, name in enumerate(controls):
                rect = pygame.Rect(410 + n * 22, 595, 116, 46)
                namespace[name] = rect  # same assignment performed by score_four_ui
                self.assertIs(getattr(screen, name), rect, name)
        finally:
            for name in controls:
                if existed[name]:
                    vars(screen)[name] = prior[name]
                else:
                    vars(screen).pop(name, None)

    def test_undo_uses_the_drawn_button_not_old_location(self):
        rect = pygame.Rect(427, 596, 116, 46)
        screen.score_four_namespace()['score_four_undo_rect'] = rect
        with patch.object(self.game, 'undo', return_value=True) as undo:
            self.click(rect)
        undo.assert_called_once_with()

    def test_hint_works_when_cooldown_is_over(self):
        rect = pygame.Rect(691, 596, 116, 46)
        screen.score_four_namespace()['score_four_hint_rect'] = rect
        self.game.puzzle_start_time = time.monotonic() - 31
        self.assertTrue(self.game.solo_hint_available())
        with patch.object(self.game, 'request_solo_hint', return_value=True) as hint:
            self.click(rect)
        hint.assert_called_once_with()

    def test_reset_uses_same_namespace_as_drawing(self):
        rect = pygame.Rect(559, 596, 116, 46)
        screen.score_four_namespace()['score_four_reset_rect'] = rect
        with patch.object(self.game, 'reset_current_puzzle', return_value=True) as reset:
            self.click(rect)
        reset.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
