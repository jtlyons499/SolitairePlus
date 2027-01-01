"""Headless layout checks with actual Pygame fonts and surfaces."""
import ast
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame
from solitaireplus.ui.layout_text import draw_pair, render_fitted, wrapped_lines
from solitaireplus.menus import achievements_screen as achievements
from solitaireplus.npc.personality import personality_summary

ROOT = Path(__file__).resolve().parents[2]


class LayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.font.init()
        cls.small = pygame.font.SysFont(None, 24)
        cls.medium = pygame.font.SysFont(None, 27)
        cls.large = pygame.font.SysFont(None, 34)
        cls.title = pygame.font.SysFont(None, 60)

    def test_fit_text_preserves_normal_size_and_bounds_long_text(self):
        normal = self.small.render("3,210", True, (20, 20, 20))
        self.assertEqual(render_fitted(self.small, "3,210", (20,20,20), 120, 24).get_size(),
                         normal.get_size())
        fitted = render_fitted(self.small, "$123,456,789,012,345,678", (20,20,20), 140, 20)
        self.assertLessEqual(fitted.get_width(), 140)
        self.assertLessEqual(fitted.get_height(), 20)
        self.assertGreater(fitted.get_width(), 0)

    def test_right_aligned_fields_and_non_overlap(self):
        surface = pygame.Surface((400, 144))
        for dims, width in [((13,114,374,22),138), ((40,56,268,24),111), ((18,28,284,24),90)]:
            rect = pygame.Rect(*dims)
            for label, value in [("Global Rating:", "1,000"),
                                 ("Texas Hold'em", "-$123,456,789,012,345 / $30,000,000"),
                                 ("Level:", "UNLOCKED"), ("Side Job:", "Extremely long position name")]:
                with self.subTest(rect=rect, label=label, value=value):
                    left, right = draw_pair(surface,self.small,label,value,rect,width)
                    self.assertTrue(rect.contains(left))
                    self.assertTrue(rect.contains(right))
                    self.assertLess(left.right, right.left)
                    self.assertEqual(left.left, rect.left)
                    self.assertEqual(right.right, rect.right)
                    self.assertEqual(left.centery, right.centery)

    def test_grid_uses_all_available_width_and_scroll_reaches_last_row(self):
        screen = achievements
        self.assertLessEqual(screen.COLUMNS * screen.CARD_W + (screen.COLUMNS-1)*screen.CARD_GAP_X,
                             screen.GRID_RECT.width)
        rows = (len(screen.ACHIEVEMENT_DEFINITIONS) + screen.COLUMNS-1)//screen.COLUMNS
        bottom = screen.GRID_RECT.y + rows*screen.CARD_H + (rows-1)*screen.CARD_GAP_Y
        self.assertEqual(bottom-screen.get_max_scroll(),screen.GRID_RECT.bottom)
        self.assertEqual(screen.clamp_scroll(-300),0)
        self.assertEqual(screen.clamp_scroll(10**9),screen.get_max_scroll())

    def test_all_actual_achievement_descriptions_fit(self):
        for row in achievements.ACHIEVEMENT_DEFINITIONS:
            for description in (row.get("description",""),row.get("locked_description","")):
                if not description:
                    continue
                lines = wrapped_lines(self.small,description,achievements.CARD_W-114,3)
                self.assertEqual(" ".join(lines), " ".join(description.split()), row["id"])
                self.assertTrue(all(self.small.size(line)[0] <= achievements.CARD_W-114 for line in lines))

    def test_render_all_cards_with_large_negative_progress_and_unlocked(self):
        surface=pygame.Surface((1366,768))
        definitions=achievements.ACHIEVEMENT_DEFINITIONS
        unlocked=[row["id"] for row in definitions[::3] if
                  row.get("condition", (None,None))[1] != "holdem_lifetime_net_profit"]
        state=dict(unlocked=unlocked, stats={"holdem_lifetime_net_profit":-123456789012345678})
        seen=[]
        original_clip=surface.get_clip()
        def check_pair(target, font, label, value, rect, label_width, **kwargs):
            left,right=draw_pair(target,font,label,value,rect,label_width,**kwargs)
            self.assertEqual(right.right,rect.right)
            self.assertLessEqual(left.right+8,right.left)
            self.assertTrue(rect.contains(left))
            if value:
                self.assertTrue(rect.contains(right))
            else:
                self.assertEqual(right.width, 0)
            seen.append(value)
        with patch.object(achievements,"_load_optional",return_value=None), patch.object(achievements,"draw_pair",side_effect=check_pair):
            for scroll in sorted(set([*range(0, achievements.get_max_scroll(), 3*achievements.SCROLL_STEP),
                                      achievements.get_max_scroll()])):
                achievements.draw_achievements_screen(
                    surface,None,state,scroll,lambda **_:surface.fill((0,0,0)),
                    lambda *a,**k:None,lambda *a,**k:None,self.title,self.large,self.small)
                self.assertEqual(surface.get_clip(),original_clip)
        self.assertGreaterEqual(len(seen),len(definitions))
        self.assertIn("UNLOCKED",seen)
        self.assertTrue(any("-$123,456,789,012,345,678" in value for value in seen))

    def test_popup_accepts_long_cosmetic_and_fan_value(self):
        surface=pygame.Surface((1366,768))
        with patch.object(achievements,"_load_optional",return_value=None):
            achievements.draw_achievement_popup(surface,{"title":"A very long achievement name "*5},
                    100,10**15,"A long reward name "*6,self.large,self.small)

    def test_career_sidebar_draws_large_values_inside_the_panel(self):
        source=ROOT/"solitaireplus/career/hub_screen.py"
        text=source.read_text(encoding="utf-8")
        first=text.index("    # Name\n",text.index("    # Avatar panel"))
        last=text.index("    games_rect =",first)
        import textwrap
        code=compile(textwrap.dedent(text[first:last]),str(source),"exec")
        surface=pygame.Surface((320,768))
        state=SimpleNamespace(player_name="Very Long Player Name "*6,career_prestige=1,
                              player_level=50,player_xp=10**15,player_xp_to_next=None,
                              career_rating=10**10,career_cash=10**15,career_day=123456,
                              career_fans=10**14,career_rounds_won=10**10,
                              career_challenges_won=10**8,career_total_moves=10**14)
        seen=[]
        def pair(target,font,label,value,rect,label_width,**kwargs):
            left,right=draw_pair(target,font,label,value,rect,label_width,**kwargs)
            self.assertTrue(rect.contains(left))
            self.assertTrue(rect.contains(right))
            self.assertLess(left.right,right.left)
            self.assertEqual(right.right,rect.right)
            seen.append((label,str(value),right.right))
        env=dict(pygame=pygame,window=SimpleNamespace(game_surface=surface),state=state,
                 fonts=SimpleNamespace(option_label_font=self.large,option_value_font=self.medium,
                                       difficulty_detail_font=self.small),
                 render_fitted=render_fitted,draw_pair=pair,
                 leaderboard_engine=SimpleNamespace(get_career_leaderboard=lambda:[{"is_player":True}]),
                 career_names=SimpleNamespace(get_career_residence_name=lambda:"Very Long Residence Name "*3,
                                              get_career_job_name=lambda:"Very Long Job Title "*3),
                 get_career_hub_image=lambda *a:None,prestige=SimpleNamespace(refresh=lambda *a:None),
                 career_hub_controls=SimpleNamespace(stats_panel_rect=pygame.Rect(0,615,320,94)))
        exec(code,env)
        self.assertEqual(len(seen),13)
        self.assertIn(("Cash:","$1,000,000,000,000,000",308),seen)
        self.assertIn(("XP:","1,000,000,000,000,000 / MAX",302),seen)

    def test_leaderboard_long_name_rating_and_movement_render(self):
        # Execute the real draw function with isolated data and font objects.
        source=ROOT/"solitaireplus/career/leaderboards_screen.py"
        node=next(n for n in ast.parse(source.read_text(encoding="utf-8")).body
                  if isinstance(n,ast.FunctionDef) and n.name=="draw_career_leaderboards")
        surface=pygame.Surface((1366,768))
        entries=[{"name":"A very long player name "*5,"country":"USA",
                  "rating":10**13+i,"last_change":(-1)**i*123456789,
                  "is_player":i==0} for i in range(20)]
        state=SimpleNamespace(career_leaderboard_rating_key="overall",career_rating=10**13,
                              career_ratings={"overall":10**13},career_leaderboard_page=0, game_mouse_pos=None)
        fit_calls=[]
        def record_fit(font,text,color,width,height):
            fitted=render_fitted(font,text,color,width,height)
            self.assertLessEqual(fitted.get_width(),width)
            self.assertLessEqual(fitted.get_height(),height)
            fit_calls.append(str(text))
            return fitted
        env=dict(pygame=pygame,BASE_WIDTH=1366,state=state,window=SimpleNamespace(game_surface=surface),
                 RATING_DISPLAY_NAMES={"overall":"Global Rating"},
                 web_pages=SimpleNamespace(draw_career_browser_header=lambda *a:None,career_subpage_back_rect=pygame.Rect(0,0,10,10)),
                 leaderboard_engine=SimpleNamespace(get_player_leaderboard_rank=lambda *a:1,get_career_leaderboard=lambda *a:entries),
                 fonts=SimpleNamespace(menu_title_font=self.title,option_label_font=self.large,option_value_font=self.medium,
                                       difficulty_detail_font=self.small,leaderboard_tiny_font=pygame.font.SysFont(None,16)),
                 buttons=SimpleNamespace(draw_button=lambda *a,**k:None),
                 career_leaderboard_rating_prev_rect=pygame.Rect(0,0,10,10),
                 career_leaderboard_rating_next_rect=pygame.Rect(0,0,10,10),
                 career_leaderboard_prev_rect=pygame.Rect(0,0,10,10),
                 career_leaderboard_next_rect=pygame.Rect(0,0,10,10),
                 get_country_flag_surface=lambda *a:None,personality_summary=personality_summary,render_fitted=record_fit)
        from solitaireplus.career import leaderboards_screen, watchlist
        env.update(filtered_rows=lambda key:watchlist.filter_rows(entries, ""),
                   _runtime_state=SimpleNamespace(_query="", _focus=False, _followed=False),
                   **{name:getattr(leaderboards_screen,name) for name in ("_search_rect","_clear_rect","_watch_rect")})
        exec(compile(ast.Module(body=[node],type_ignores=[]),str(source),"exec"),env)
        env["draw_career_leaderboards"]()
        self.assertIn("+123,456,789",fit_calls)
        self.assertIn("-123,456,789",fit_calls)
        self.assertEqual(len(state.career_leaderboard_bio_rects),20)
        for rect, entry in state.career_leaderboard_bio_rects:
            self.assertTrue(surface.get_rect().contains(rect))


if __name__ == "__main__":
    unittest.main()
