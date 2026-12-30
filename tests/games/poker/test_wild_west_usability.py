import unittest
import ast
from pathlib import Path
from tools.play_wild_west_holdem import new_table, pump_table, next_hand_or_restart

class WildWestUsabilityTests(unittest.TestCase):
    def test_real_table_still_starts(self):
        table=new_table()
        self.assertTrue(table.engine.start_hand())
        self.assertIn(pump_table(table.engine), ('player','complete'))
    def test_launcher_has_mouse_and_keyboard(self):
        source=Path(__file__).resolve().parents[3] / 'tools' / 'play_wild_west_holdem.py'
        tree=ast.parse(source.read_text(encoding='utf-8'))
        self.assertTrue(any(isinstance(n,ast.Attribute) and n.attr=='MOUSEBUTTONDOWN' for n in ast.walk(tree)))
        self.assertTrue(any(isinstance(n,ast.Attribute) and n.attr=='KEYDOWN' for n in ast.walk(tree)))
    def test_legacy_entry_points_preserved(self):
        self.assertTrue(callable(next_hand_or_restart))
        self.assertTrue(callable(pump_table))
