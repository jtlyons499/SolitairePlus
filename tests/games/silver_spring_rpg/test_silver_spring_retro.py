import ast
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from solitaireplus.games.silver_spring_rpg.pygame_ui import PygameUI
from solitaireplus.games.silver_spring_rpg import pygame_ui

class RetroComputerTests(unittest.TestCase):
    def setUp(self):
        self.ui = PygameUI.__new__(PygameUI)
        self.ui._show_custom_cursor = True
        self.ui.screen = Mock()
        self.state = {"mode": "metro_desktop", "metro_desktop": {}}
        self.handlers = {key: Mock() for key in (
            "draw_metro_desktop", "draw_mind_maze", "handle_metro_desktop_click",
            "handle_metro_desktop_window_click", "answer_question", "try_move")}

    def test_modal_draw_and_escape(self):
        pg = pygame_ui.pygame
        with patch.object(pg.event, "get", side_effect=[[], [SimpleNamespace(type=pg.KEYDOWN, key=pg.K_ESCAPE)]]), \
             patch.object(pg.mouse, "set_visible") as cursor, patch.object(pg.display, "flip"):
            self.ui.run_special_mode(self.state, self.handlers)
        self.handlers["draw_metro_desktop"].assert_called_once_with(self.ui.screen, self.state)
        self.assertIsNone(self.state["mode"])
        self.assertIsNone(self.ui._special_context)
        cursor.assert_called_with(False)

    def test_mind_maze_escape_returns_to_desktop(self):
        pg = pygame_ui.pygame
        self.state.update(mode="mind_maze", mind_maze={"difficulty": 1})
        esc = SimpleNamespace(type=pg.KEYDOWN, key=pg.K_ESCAPE)
        with patch.object(pg.event, "get", side_effect=[[], [esc], [], [esc]]), \
             patch.object(pg.mouse, "set_visible"), patch.object(pg.display, "flip"):
            self.ui.run_special_mode(self.state, self.handlers)
        self.handlers["draw_mind_maze"].assert_called_once_with(self.ui.screen, self.state)
        self.handlers["draw_metro_desktop"].assert_called_once_with(self.ui.screen, self.state)
        self.assertIsNone(self.ui._special_context)

    def test_music_only_on_transition(self):
        path = Path(pygame_ui.__file__).with_name("main.py")
        tree = ast.parse(path.read_text(encoding="utf-8"))
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_desktop_music_once")
        play = Mock()
        ns = {"play_special_mode_music": play}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(path), "exec"), ns)
        for _ in range(3): ns["_desktop_music_once"](self.state, "metro_desktop")
        ns["_desktop_music_once"](self.state, "mind_maze")
        self.assertEqual(play.call_count, 2)

if __name__ == "__main__": unittest.main()
