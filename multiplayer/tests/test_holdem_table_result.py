import unittest
from types import SimpleNamespace
from mp_showdown import table_result

class TableResultTests(unittest.TestCase):
    def test_showdown_uses_full_authoritative_hand(self):
        g=SimpleNamespace(names=['Host','Guest'],last_pot_awards=[{'winners':[1],'hand':'Two pair, aces and kings'}])
        self.assertEqual(table_result(g),('Guest wins','Two pair, aces and kings'))
    def test_uncontested_is_not_a_hand_rank(self):
        g=SimpleNamespace(names=['Host','Guest'],last_pot_awards=[{'winners':[0],'hand':''}])
        self.assertEqual(table_result(g),('Host wins','Uncontested — everyone else folded'))
    def test_split_and_side_pots(self):
        g=SimpleNamespace(names=['Host','Guest'],last_pot_awards=[{'winners':[0,1],'hand':'Straight'},{'winners':[1],'hand':'Flush'}])
        title,description=table_result(g)
        self.assertEqual(title,'Host, Guest split the main pot')
        self.assertIn('Straight',description);self.assertIn('1 side pot(s)',description)
