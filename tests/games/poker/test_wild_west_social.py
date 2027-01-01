import unittest
from solitaireplus.games.poker.wild_west_reactions import (
    DISPOSITIONS, opponent_distrust, record_player_etiquette
)
from tools.play_wild_west_holdem import new_table


class WildWestReactionTests(unittest.TestCase):
    def setUp(self):
        self.table = new_table()

    def test_distinct_dispositions(self):
        self.assertEqual(len(DISPOSITIONS), 4)
        self.assertGreater(DISPOSITIONS["ww_silas"].suspicion,
                           DISPOSITIONS["ww_clara"].suspicion)

    def test_illegal_check_changes_each_npc_differently(self):
        record_player_etiquette(self.table, "check", False, "Illegal check! +16 mistakes")
        values = {npc: value for npc, value, _ in opponent_distrust(self.table)}
        self.assertGreater(values["ww_silas"], values["ww_clara"])

    def test_legal_action_rebuilds_trust(self):
        record_player_etiquette(self.table, "check", False, "Illegal check! +16 mistakes")
        before = dict((npc, value) for npc, value, _ in opponent_distrust(self.table))
        record_player_etiquette(self.table, "call", True, "CALL accepted")
        after = dict((npc, value) for npc, value, _ in opponent_distrust(self.table))
        self.assertTrue(all(after[npc] < before[npc] for npc in before))

    def test_invalid_input_no_reaction(self):
        record_player_etiquette(self.table, "raise", False, "Enter a valid wager amount.")
        self.assertTrue(all(value == 50 for _, value, _ in opponent_distrust(self.table)))

    def test_no_persistent_career_state(self):
        record_player_etiquette(self.table, "check", False, "Illegal check! +16 mistakes")
        self.assertTrue(all(value == 50 for _, value, _ in opponent_distrust(new_table())))


if __name__ == "__main__":
    unittest.main()
