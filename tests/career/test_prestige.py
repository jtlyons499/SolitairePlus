import unittest
from types import SimpleNamespace
from solitaireplus.career import prestige
from solitaireplus.career.ratings import make_player_rating_bundle

class PrestigeTests(unittest.TestCase):
    def make_state(self):
        return SimpleNamespace(career_prestige=0, career_prestige_eligible=False,
            career_rating=4000, career_ratings=make_player_rating_bundle(), career_fans=1000000,
            career_cash=90000, career_residence="towers", career_owned_residences=["towers","summit"],
            career_job="airline_pilot", career_last_fan_change=3, career_last_fan_reason="win",
            career_fan_trend=[3], career_fan_rewarded_jobs=set(), career_fan_news_milestones={1000},
            career_rating_news_flags=set(), career_news_items=[], unlocked_menu_backgrounds={"old"},
            unlocked_felts=set(), unlocked_titles=set(), player_xp=100000, player_level=50, player_xp_to_next=None, level_up_queue=[1], current_level_up_data={"level":50}, career_rounds_won=99)
    def test_sticky(self):
        s=self.make_state(); self.assertTrue(prestige.refresh(s)); s.career_fans=0
        self.assertTrue(prestige.refresh(s))
    def test_level_required(self):
        s=self.make_state(); s.player_level=49; self.assertFalse(prestige.refresh(s))
        s.player_level=50; self.assertTrue(prestige.refresh(s)); s.player_level=49; self.assertTrue(prestige.refresh(s))
    def test_both_required(self):
        s=self.make_state(); s.career_rating=3999; self.assertFalse(prestige.refresh(s))
    def test_reset_and_preserve(self):
        s=self.make_state(); old=prestige.transition(s)
        self.assertEqual(s.career_prestige,1); self.assertEqual(s.career_cash,0); self.assertEqual(s.career_fans,0)
        self.assertTrue(all(v==1000 for v in s.career_ratings.values()))
        self.assertEqual(s.career_owned_residences,["dingy_apartment","towers"])
        self.assertEqual(s.player_xp,0); self.assertEqual(s.player_level,1); self.assertEqual(s.player_xp_to_next,100); self.assertEqual(s.level_up_queue,[]); self.assertIsNone(s.current_level_up_data); self.assertEqual(s.career_rounds_won,99)
        self.assertIn("old",s.unlocked_menu_backgrounds); self.assertIn("bg_fresh_start",s.unlocked_menu_backgrounds)
        with self.assertRaises(ValueError): prestige.transition(s)
        prestige.rollback(s,old); self.assertEqual(s.career_cash,90000); self.assertEqual(s.career_prestige,0); self.assertEqual(s.player_level,50); self.assertEqual(s.player_xp,100000); self.assertEqual(s.level_up_queue,[1])
    def test_reward_reconciliation(self):
        s=self.make_state(); s.career_prestige=1; prestige.grant_cosmetics(s); prestige.grant_cosmetics(s)
        self.assertEqual(s.unlocked_titles,{"title_the_prestige"})
