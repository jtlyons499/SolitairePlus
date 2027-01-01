"""Career leaderboards screen (moved out of legacy.py)."""
from solitaireplus.games.solitaire.rules import BASE_WIDTH
from solitaireplus.career.ratings import RATING_DISPLAY_NAMES
from solitaireplus.career.ratings import RATING_KEYS
from solitaireplus.career.asset_images import get_country_flag_surface
from solitaireplus.npc.personality import personality_summary
import pygame
from solitaireplus.career import watchlist
from solitaireplus.ui.layout_text import render_fitted
from solitaireplus.app import state
from solitaireplus.app import state_names
from solitaireplus.app.lazy import lazy
web_pages = lazy("solitaireplus.career.web_pages")
leaderboard_engine = lazy("solitaireplus.career.leaderboard_engine")
window = lazy("solitaireplus.app.window")
ui_text = lazy("solitaireplus.ui.text")
sounds = lazy("solitaireplus.app.sounds")
fonts = lazy("solitaireplus.app.fonts")
buttons = lazy("solitaireplus.ui.buttons")


from types import SimpleNamespace as _RuntimeNamespace

_runtime_state = _RuntimeNamespace()
_runtime_state._query = ""
_runtime_state._focus = False
_runtime_state._followed = False
_search_rect = pygame.Rect(205, 164, 250, 32)
_clear_rect = pygame.Rect(459, 164, 42, 32)
_watch_rect = pygame.Rect(875, 164, 285, 32)


def reset_view():
    _runtime_state._query = ""
    _runtime_state._focus = _runtime_state._followed = False
    state.career_leaderboard_page = 0


def filtered_rows(rating_key):
    return watchlist.filter_rows(leaderboard_engine.get_career_leaderboard(rating_key),
                                 _runtime_state._query, set(watchlist.ids(state)) if _runtime_state._followed else None)


def get_career_leaderboard_total_pages(
        entries_per_page=20,
        rating_key=None
):
    leaderboard = filtered_rows(rating_key)

    return max(
        1,
        (
            len(leaderboard)
            + entries_per_page
            - 1
        )
        // entries_per_page
    )

career_leaderboard_prev_rect = pygame.Rect(
    430,
    700,
    80,
    45
)

career_leaderboard_next_rect = pygame.Rect(
    855,
    700,
    80,
    45
)

career_leaderboard_rating_prev_rect = pygame.Rect(
    510,
    164,
    42,
    30
)

career_leaderboard_rating_next_rect = pygame.Rect(
    814,
    164,
    42,
    30
)

def draw_career_leaderboards():

    state.career_leaderboard_bio_rects = []

    window.game_surface.fill(
        (
            235,
            235,
            225
        )
    )

    # ==================================================
    # Browser
    # ==================================================

    web_pages.draw_career_browser_header(
        "https://www.cardrankings.net"
    )

    # ==================================================
    # Title / selected rating
    # ==================================================

    title = fonts.menu_title_font.render(
        "INTERNATIONAL CARD RANKINGS",
        True,
        (
            0,
            0,
            0
        )
    )

    title_rect = title.get_rect(
        center=(
            BASE_WIDTH // 2,
            103
        )
    )

    window.game_surface.blit(
        title,
        title_rect
    )

    rating_label = RATING_DISPLAY_NAMES.get(
        state.career_leaderboard_rating_key,
        "Global"
    )

    player_rank = (
        leaderboard_engine.get_player_leaderboard_rank(
            state.career_leaderboard_rating_key
        )
    )

    selected_player_rating = state.career_ratings.get(
        state.career_leaderboard_rating_key,
        state.career_rating
    )

    player_info = (
        f"Your Rank: #{player_rank}     "
        f"{rating_label}: "
        f"{selected_player_rating:,}"
    )

    player_surface = render_fitted(fonts.option_label_font, player_info, (0, 0, 0), BASE_WIDTH - 80, 30)

    player_rect = (
        player_surface.get_rect(
            center=(
                BASE_WIDTH // 2,
                140
            )
        )
    )

    window.game_surface.blit(
        player_surface,
        player_rect
    )

    buttons.draw_button(
        career_leaderboard_rating_prev_rect,
        "<",
        font=fonts.difficulty_detail_font
    )

    buttons.draw_button(
        career_leaderboard_rating_next_rect,
        ">",
        font=fonts.difficulty_detail_font
    )

    filter_surface = (
        fonts.option_value_font.render(
            "Sort by: " + {"overall": "Global", "strategy": "Strategy", "poker": "Poker", "casino": "Casino"}.get(state.career_leaderboard_rating_key, "Global"),
            True,
            (
                20,
                20,
                20
            )
        )
    )

    filter_rect = filter_surface.get_rect(
        center=(
            BASE_WIDTH // 2,
            179
        )
    )

    window.game_surface.blit(
        filter_surface,
        filter_rect
    )

    # ==================================================
    # Table
    # ==================================================

    leaderboard = filtered_rows(state.career_leaderboard_rating_key)
    state.career_leaderboard_page = min(state.career_leaderboard_page, max(0, (len(leaderboard)-1)//20))
    pygame.draw.rect(window.game_surface, (255,255,255), _search_rect, border_radius=4)
    pygame.draw.rect(window.game_surface, (48,91,75) if _runtime_state._focus else (110,120,130), _search_rect, 2, border_radius=4)
    font = fonts.difficulty_detail_font
    shown = _runtime_state._query
    while shown and font.size(shown)[0] > _search_rect.width-22:
        shown = shown[1:]
    label = shown or ("" if _runtime_state._focus else "Search players...")
    window.game_surface.blit(font.render(label, True, (25,35,48) if shown else (110,120,130)), (_search_rect.x+8, _search_rect.y+5))
    if _runtime_state._focus and pygame.time.get_ticks()%1000 < 500:
        x = _search_rect.x+8+font.size(shown)[0]
        pygame.draw.line(window.game_surface,(25,35,48),(x,_search_rect.y+5),(x,_search_rect.bottom-5),2)
    buttons.draw_button(_clear_rect, "X", font=font)
    buttons.draw_button(_watch_rect, "Following only" if _runtime_state._followed else "All players / Watchlist", font=font)
    if not leaderboard:
        msg = font.render("No matching players.", True, (70,70,70))
        window.game_surface.blit(msg, msg.get_rect(center=(BASE_WIDTH//2, 350)))

    entries_per_page = 20

    start_index = (
            state.career_leaderboard_page
            * entries_per_page
    )

    end_index = (
            start_index
            + entries_per_page
    )

    visible_entries = (
        leaderboard[
            start_index:end_index
        ]
    )

    left_x = 205
    right_x = 700
    first_y = 210
    row_height = 43

    # Two columns of 10.
    for index, entry in enumerate(
        visible_entries
    ):

        if index < 10:
            column_x = left_x
            row_index = index
        else:
            column_x = right_x
            row_index = index - 10

        row_rect = pygame.Rect(
            column_x,
            first_y
            + row_index
            * row_height,
            460,
            38
        )

        if entry.get(
            "is_player"
        ):
            fill_color = (
                255,
                245,
                190
            )
        else:
            fill_color = (
                250,
                250,
                250
            )

        pygame.draw.rect(
            window.game_surface,
            fill_color,
            row_rect
        )

        pygame.draw.rect(
            window.game_surface,
            (
                0,
                0,
                0
            ),
            row_rect,
            2
        )

        rank = entry["display_rank"]

        rank_surface = render_fitted(fonts.difficulty_detail_font, f"{rank}.", (0, 0, 0), 30, 25)
        window.game_surface.blit(rank_surface, rank_surface.get_rect(midright=(row_rect.x + 35, row_rect.centery)))

        # ----------------------------------------------
        # Country flag thumbnail
        # ----------------------------------------------

        flag_box = pygame.Rect(
            row_rect.x + 38,
            row_rect.y + 4,
            30,
            30
        )
        flag = get_country_flag_surface(
            entry.get("country", ""),
            (30, 20)
        )

        if flag is not None:
            flag_rect = flag.get_rect(center=flag_box.center)
            window.game_surface.blit(flag, flag_rect)
            pygame.draw.rect(
                window.game_surface,
                (85, 85, 85),
                flag_rect.inflate(2, 2),
                1
            )
        else:
            code_surface = fonts.leaderboard_tiny_font.render(
                str(entry.get("country", ""))[:3],
                True,
                (70, 70, 70)
            )
            window.game_surface.blit(
                code_surface,
                code_surface.get_rect(center=flag_box.center)
            )

        # ----------------------------------------------
        # Name + personality
        # ----------------------------------------------

        country = entry.get(
            "country",
            ""
        )

        display_name = entry.get(
            "name",
            "Unknown"
        )

        name_surface = render_fitted(fonts.difficulty_detail_font, display_name, (0, 0, 0), 168, 19)
        name_x = row_rect.x + 76
        window.game_surface.blit(name_surface, name_surface.get_rect(midleft=(name_x, row_rect.y + 12)))

        personality = personality_summary(entry.get("npc") or entry).split(" / ")[0]

        if entry.get(
            "is_player"
        ):
            personality = "You"

        personality_surface = render_fitted(fonts.leaderboard_tiny_font, personality, (95, 95, 95), 168, 14)

        window.game_surface.blit(
            personality_surface,
            (
                name_x,
                row_rect.y + 21
            )
        )

        # ----------------------------------------------
        # Rating
        # ----------------------------------------------

        rating_surface = render_fitted(fonts.difficulty_detail_font, f"{round(entry['rating']):,}",
                                       (0, 0, 0), 102, 25)
        rating_rect = rating_surface.get_rect(midright=(row_rect.x + 355, row_rect.centery))
        window.game_surface.blit(rating_surface, rating_rect)

        # ----------------------------------------------
        # Last movement in the selected game category
        # ----------------------------------------------

        # Keep fractional progress in saves; leaderboard movements are whole points.
        rating_change = int(round(entry.get("last_change", 0)))

        if rating_change > 0:
            change_text = (
                f"+{rating_change:,}"
            )
            change_color = (
                25,
                140,
                45
            )

        elif rating_change < 0:
            change_text = f"{rating_change:,}"
            change_color = (
                190,
                35,
                35
            )

        else:
            change_text = ""

        if change_text:
            change_surface = render_fitted(fonts.difficulty_detail_font, change_text, change_color, 53, 25)
            window.game_surface.blit(change_surface,
                                     change_surface.get_rect(midright=(row_rect.x + 415, row_rect.centery)))

        # ----------------------------------------------
        # View Bio
        # ----------------------------------------------

        bio_surface = (
            fonts.difficulty_detail_font.render(
                "Bio",
                True,
                (
                    20,
                    70,
                    170
                )
            )
        )

        bio_rect = (
            bio_surface.get_rect(
                right=(
                        row_rect.right
                        - 9
                ),
                centery=(
                    row_rect.centery
                )
            )
        )

        bio_hit = pygame.Rect(row_rect.right-43, row_rect.y+2, 41, row_rect.height-4)
        if state.game_mouse_pos is not None and bio_hit.collidepoint(state.game_mouse_pos):
            pygame.draw.rect(window.game_surface, (210,225,245), bio_hit, border_radius=4)
        window.game_surface.blit(bio_surface, bio_surface.get_rect(center=bio_hit.center))

        state.career_leaderboard_bio_rects.append(
            (
                bio_hit.copy(),
                entry
            )
        )

    # ==================================================
    # Player outside visible page
    # ==================================================

    if (
        player_rank is not None
        and not any(row.get("is_player") for row in visible_entries)
    ):

        outside_text = (
            f"You are #{player_rank} in {rating_label} "
            f"with {selected_player_rating:,} Rating."
        )

        outside_surface = render_fitted(fonts.option_label_font, outside_text, (0, 0, 0), BASE_WIDTH - 80, 28)

        outside_rect = (
            outside_surface.get_rect(
                center=(
                    BASE_WIDTH // 2,
                    655
                )
            )
        )

        window.game_surface.blit(
            outside_surface,
            outside_rect
        )

    # ==================================================
    # Leaderboard Pagination
    # ==================================================

    total_pages = max(
        1,
        (
                len(leaderboard)
                + entries_per_page
                - 1
        )
        // entries_per_page
    )

    if state.career_leaderboard_page > 0:
        buttons.draw_button(
            career_leaderboard_prev_rect,
            "<"
        )

    if (
            state.career_leaderboard_page
            < total_pages - 1
    ):
        buttons.draw_button(
            career_leaderboard_next_rect,
            ">"
        )

    page_text = (
        f"Page "
        f"{state.career_leaderboard_page + 1} "
        f"of {total_pages}"
    )

    page_surface = (
        fonts.difficulty_detail_font.render(
            page_text,
            True,
            (
                0,
                0,
                0
            )
        )
    )

    page_rect = (
        page_surface.get_rect(
            center=(
                BASE_WIDTH // 2,
                675
            )
        )
    )

    window.game_surface.blit(
        page_surface,
        page_rect
    )

    buttons.draw_button(
        web_pages.career_subpage_back_rect,
        "Return to Career"
    )


def handle_event(event):
    """Old main-loop event branch for STATE_CAREER_LEADERBOARDS."""
    if _runtime_state._focus and event.type == pygame.KEYDOWN:
        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_ESCAPE):
            _runtime_state._focus = False
        elif event.key == pygame.K_BACKSPACE:
            _runtime_state._query = _runtime_state._query[:-1]
            state.career_leaderboard_page = 0
        elif getattr(event, "unicode", "").isprintable() and len(_runtime_state._query) < 60:
            _runtime_state._query += event.unicode
            state.career_leaderboard_page = 0
        return
    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
        pos = state.game_mouse_pos
        if pos is None:
            return
        _runtime_state._focus = _search_rect.collidepoint(pos)
        if _runtime_state._focus:
            return
        if _clear_rect.collidepoint(pos):
            _runtime_state._query = ""
            state.career_leaderboard_page = 0
            return
        if _watch_rect.collidepoint(pos):
            _runtime_state._followed = not _runtime_state._followed
            state.career_leaderboard_page = 0
            return

    if (
            event.type
            == pygame.MOUSEBUTTONDOWN
            and event.button == 1
    ):

        total_pages = (
            get_career_leaderboard_total_pages(
                rating_key=state.career_leaderboard_rating_key
            )
        )

        bio_clicked = False
        rating_filter_clicked = False

        # ==========================================
        # Rating category selector
        # ==========================================

        if career_leaderboard_rating_prev_rect.collidepoint(
                state.game_mouse_pos
        ):
            sounds.audio.play_sound(
                "button_click"
            )

            state.current_index = RATING_KEYS.index(
                state.career_leaderboard_rating_key
            )

            state.career_leaderboard_rating_key = RATING_KEYS[
                (state.current_index - 1)
                % len(RATING_KEYS)
            ]

            state.career_leaderboard_page = 0
            rating_filter_clicked = True

        elif career_leaderboard_rating_next_rect.collidepoint(
                state.game_mouse_pos
        ):
            sounds.audio.play_sound(
                "button_click"
            )

            state.current_index = RATING_KEYS.index(
                state.career_leaderboard_rating_key
            )

            state.career_leaderboard_rating_key = RATING_KEYS[
                (state.current_index + 1)
                % len(RATING_KEYS)
            ]

            state.career_leaderboard_page = 0
            rating_filter_clicked = True

        # ==========================================
        # Bio links
        # ==========================================

        if not rating_filter_clicked:
            for bio_rect, entry in state.career_leaderboard_bio_rects:

                if bio_rect.collidepoint(
                        state.game_mouse_pos
                ):
                    sounds.audio.play_sound(
                        "button_click"
                    )

                    state.selected_leaderboard_entry = (
                        entry
                    )

                    from solitaireplus.career import leaderboard_bio_screen
                    leaderboard_bio_screen.set_return_to_pr(False)
                    state.current_state = state_names.STATE_CAREER_LEADERBOARD_BIO

                    bio_clicked = True

                    break

        # Previous pagination logic continues below.

        # ==========================================
        # Previous Page
        # ==========================================

        if (
                not bio_clicked
                and not rating_filter_clicked
                and state.career_leaderboard_page > 0
                and career_leaderboard_prev_rect.collidepoint(
            state.game_mouse_pos
        )
        ):
            sounds.audio.play_sound(
                "button_click"
            )

            state.career_leaderboard_page -= 1

        # ==========================================
        # Next Page
        # ==========================================

        elif (
                not bio_clicked
                and not rating_filter_clicked
                and state.career_leaderboard_page
                < total_pages - 1
                and career_leaderboard_next_rect.collidepoint(
            state.game_mouse_pos
        )
        ):
            sounds.audio.play_sound(
                "button_click"
            )

            state.career_leaderboard_page += 1

        # ==========================================
        # Return to Career
        # ==========================================

        elif (
                not bio_clicked
                and not rating_filter_clicked
                and web_pages.career_subpage_back_rect.collidepoint(
            state.game_mouse_pos
        )
        ):
            sounds.audio.play_sound(
                "button_click"
            )

            state.current_state = state_names.STATE_CAREER_HUB


def draw():
    """Old draw-chain branch for STATE_CAREER_LEADERBOARDS."""

    draw_career_leaderboards()
