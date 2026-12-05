import unittest
import pygame
from solitaireplus.games.silver_spring_rpg.pygame_ui import PygameUI

class InterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.font.init()

    def setUp(self):
        self.ui = PygameUI(pygame.Surface((2080, 1080)), font_size=26, sidebar_w=480)

    def test_cursor_uses_logical_scale(self):
        self.assertEqual(self.ui._ui_scale(), 1.0)

    def test_long_word_wrap(self):
        word = "W" * 100
        lines = self.ui._wrap_lines([word], 100)
        self.assertEqual("".join(lines), word)
        self.assertTrue(all(self.ui.font.size(line)[0] <= 100 for line in lines))

    def test_long_option_does_not_block_pagination(self):
        options = [("a", "long " * 300), ("b", "Continue")]
        buttons, pages, _ = self.ui._layout_buttons(options)
        self.assertGreaterEqual(pages, 1)
        keys = []
        for page in range(pages):
            buttons, _, _ = self.ui._layout_buttons(options, page)
            keys.extend(key for _, key, _ in buttons)
            self.assertTrue(all(r.bottom <= self.ui.btn_rect.bottom - 50 for r, _, _ in buttons))
        self.assertEqual(keys, ["a", "b"])

    def test_empty_menu(self):
        self.assertEqual(self.ui._layout_buttons([]), ([], 1, 0))

if __name__ == "__main__":
    unittest.main()
