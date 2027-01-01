"""Customize screen: backgrounds, felts, card backs, titles, cursors (moved out of legacy.py)."""
from solitaireplus.ui.artwork import cached_artwork
from solitaireplus.games.poker.card_art import poker_card_fronts, poker_card_back
from solitaireplus.profile.achievements import ACHIEVEMENT_DEFINITIONS
from solitaireplus.games.solitaire.rules import BASE_WIDTH
from solitaireplus.app.settings import FELTS
from solitaireplus.app.settings import LEVEL_UNLOCKS
from solitaireplus.app.settings import MENU_BACKGROUNDS
from solitaireplus.app.settings import TITLES
from solitaireplus.profile.unlocks import lock_reason
import os
import pygame
from solitaireplus.profile.unlocks import rating_lock_progress
from solitaireplus.app import state
from solitaireplus.app import state_names
from solitaireplus.profile.unlocks import unlock_ratings
from solitaireplus.app.lazy import lazy
career_saving = lazy("solitaireplus.career.career_saving")
images = lazy("solitaireplus.ui.images")
table = lazy("solitaireplus.games.solitaire.table")
window = lazy("solitaireplus.app.window")
ui_text = lazy("solitaireplus.ui.text")
sounds = lazy("solitaireplus.app.sounds")
panels = lazy("solitaireplus.ui.panels")
fonts = lazy("solitaireplus.app.fonts")
cursors = lazy("solitaireplus.ui.cursors")
buttons = lazy("solitaireplus.ui.buttons")
assets = lazy("solitaireplus.app.assets")


# ==================================================
# CUSTOMIZATION UI
# ==================================================

customize_backgrounds_rect = pygame.Rect(
    250,
    120,
    200,
    50
)

customize_felts_rect = pygame.Rect(
    472,
    120,
    200,
    50
)

customize_titles_rect = pygame.Rect(
    694,
    120,
    200,
    50
)

customize_cursors_rect = pygame.Rect(
    916,
    120,
    200,
    50
)


customize_item_rects = [
    pygame.Rect(175, 215, 300, 190),
    pygame.Rect(533, 215, 300, 190),
    pygame.Rect(891, 215, 300, 190),

    pygame.Rect(175, 435, 300, 190),
    pygame.Rect(533, 435, 300, 190),
    pygame.Rect(891, 435, 300, 190),
]


customize_prev_rect = pygame.Rect(
    300,
    670,
    180,
    50
)

customize_back_rect = pygame.Rect(
    593,
    670,
    180,
    50
)

customize_next_rect = pygame.Rect(
    886,
    670,
    180,
    50
)
CUSTOMIZE_BACKGROUNDS = "backgrounds"
CUSTOMIZE_FELTS = "felts"
CUSTOMIZE_TITLES = "titles"
CUSTOMIZE_CURSORS = "cursors"

CUSTOMIZE_ITEMS_PER_PAGE = 6

from types import SimpleNamespace as _StateHolder
_ui_state = _StateHolder()
_ui_state._preview = None
_ui_state._preview_view = 'scene'
_preview_close = pygame.Rect(1120, 700, 220, 48)
_preview_scene = pygame.Rect(20, 700, 200, 48)
_preview_full = pygame.Rect(235, 700, 240, 48)


def preview_button_rect(item_rect):
    return pygame.Rect(item_rect.right - 112, item_rect.y + 6, 106, 32)


def preview_choices(category, asset_id, selected):
    result = dict(selected)
    result[category] = asset_id
    return result


def open_preview(asset_id):
    if not cosmetic_art_available(asset_id):
        return
    data, surfaces, unlocked, _ = get_customize_data()
    if asset_id not in surfaces or asset_id not in data:
        return
    _ui_state._preview = (state.customize_category, asset_id, data[asset_id]['name'], asset_id in unlocked)
    _ui_state._preview_view = 'scene'


def preview_label(text, center, size=30):
    font = ui_text.get_font(None, size)
    img = font.render(text, True, (255,255,255))
    shadow = font.render(text, True, (0,0,0))
    rect = img.get_rect(center=center)
    window.game_surface.blit(shadow, rect.move(2,2))
    window.game_surface.blit(img, rect)


def draw_preview():
    category, asset_id, name, unlocked = _ui_state._preview
    selected = preview_choices(category, asset_id, {
        CUSTOMIZE_BACKGROUNDS: state.selected_menu_background,
        CUSTOMIZE_FELTS: state.selected_felt,
        CUSTOMIZE_TITLES: state.selected_title,
        CUSTOMIZE_CURSORS: state.selected_cursor,
    })
    s = window.game_surface
    background = assets.menu_background_surfaces[selected[CUSTOMIZE_BACKGROUNDS]]
    s.blit(cached_artwork(background), (0,0))
    if _ui_state._preview_view == 'full' and category == CUSTOMIZE_BACKGROUNDS:
        # Leave the entire image unobstructed. Escape or click returns to the catalog.
        return
    if _ui_state._preview_view == 'full' and category == CUSTOMIZE_FELTS:
        s.blit(cached_artwork(assets.felt_surfaces[asset_id], s.get_size()), (0,0))
        return
    title = assets.title_surfaces.get(selected[CUSTOMIZE_TITLES])
    if title is not None:
        s.blit(cached_artwork(title), (0,0))
    if _ui_state._preview_view == 'scene':
        # Same table dimensions and elliptical felt mask as singleplayer Hold'em.
        outer = pygame.Rect(233, 105, 900, 460)
        inner = outer.inflate(-30,-30)
        pygame.draw.ellipse(s, (75,48,30), outer)
        felt = cached_artwork(assets.felt_surfaces[selected[CUSTOMIZE_FELTS]])
        layer = _preview_felt(felt, inner.size)
        s.blit(layer, inner.topleft)
        pygame.draw.ellipse(s, (255,255,255), inner, 2)
        cards = list(poker_card_fronts(table.game).values())
        for index, image in enumerate(cards[:5]):
            s.blit(pygame.transform.smoothscale(image,(72,101)), (483+80*index, 265))
        back = poker_card_back(table.game)
        for x,y in [(420,155),(850,155),(310,330),(980,330)]:
            for offset in (0,35):
                s.blit(pygame.transform.smoothscale(back,(54,76)), (x+offset,y))
        for index, image in enumerate(cards[5:7]):
            s.blit(pygame.transform.smoothscale(image,(84,118)), (590+90*index, 445))
        preview_label('POT  $500', (683,235), 28)
    preview_label(getattr(state,'player_name','Player'), (683,620), 36)
    cursor = cursors.cursor_runtime_surfaces.get(selected[CUSTOMIZE_CURSORS])
    if cursor is not None:
        s.blit(cursor,(1010,615))
        preview_label('Cursor sample',(1110,632),24)
    preview_label(name + ('  |  Locked preview' if not unlocked else '  |  Preview'), (683,675), 28)
    buttons.draw_menu_button(_preview_close,'Close Preview',state.game_mouse_pos,font=fonts.difficulty_detail_font)
    buttons.draw_menu_button(_preview_scene,'Poker Table' if _ui_state._preview_view != 'scene' else 'Identity',state.game_mouse_pos,font=fonts.difficulty_detail_font)
    if category in (CUSTOMIZE_BACKGROUNDS,CUSTOMIZE_FELTS):
        buttons.draw_menu_button(_preview_full,'Full Artwork',state.game_mouse_pos,font=fonts.difficulty_detail_font)


_ui_state._preview_felt_cache = None


def _preview_felt(felt, size):
    if _ui_state._preview_felt_cache is not None and _ui_state._preview_felt_cache[0] is felt and _ui_state._preview_felt_cache[1] == size:
        return _ui_state._preview_felt_cache[2]
    layer = pygame.Surface(size,pygame.SRCALPHA)
    layer.blit(pygame.transform.smoothscale(felt,size),(0,0))
    mask = pygame.Surface(size,pygame.SRCALPHA)
    pygame.draw.ellipse(mask,(255,255,255,255),mask.get_rect())
    layer.blit(mask,(0,0),special_flags=pygame.BLEND_RGBA_MULT)
    _ui_state._preview_felt_cache = (felt,size,layer)
    return layer


def handle_preview_event(event):
    if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
        _ui_state._preview = None
    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
        pos = state.game_mouse_pos
        if _ui_state._preview_view == 'full' and _ui_state._preview[0] in (CUSTOMIZE_BACKGROUNDS,CUSTOMIZE_FELTS):
            _ui_state._preview_view = 'scene'
        elif _preview_close.collidepoint(pos):
            _ui_state._preview = None
        elif _preview_scene.collidepoint(pos):
            _ui_state._preview_view = 'identity' if _ui_state._preview_view == 'scene' else 'scene'
        elif _preview_full.collidepoint(pos) and _ui_state._preview[0] in (CUSTOMIZE_BACKGROUNDS,CUSTOMIZE_FELTS):
            _ui_state._preview_view = 'full'
        else:
            return
        sounds.audio.play_sound('button_click')


def refresh_cosmetic_assets():
    assets.background_catalog.refresh()
    assets.title_catalog.refresh()
    if assets.felt_catalog.refresh():
        table.sync_selected_cosmetics()


def cosmetic_art_available(asset_id):
    catalog = {CUSTOMIZE_BACKGROUNDS: assets.background_catalog,
               CUSTOMIZE_FELTS: assets.felt_catalog, CUSTOMIZE_TITLES: assets.title_catalog}.get(state.customize_category)
    return catalog.available(asset_id) if catalog is not None else asset_id in cursors.cursor_runtime_surfaces


def get_customize_data():
    refresh_cosmetic_assets()
    from solitaireplus.profile.cosmetics import merge_wild_west_ownership
    merge_wild_west_ownership(state.unlocked_menu_backgrounds,state.unlocked_titles,cursors.unlocked_cursors)
    if state.current_game_mode in ("career", "head_to_head") or state.current_profile_slot is not None:
        unlock_ratings(state.career_ratings, (MENU_BACKGROUNDS, FELTS, TITLES),
                       (state.unlocked_menu_backgrounds, state.unlocked_felts, state.unlocked_titles))
    if state.customize_category == CUSTOMIZE_BACKGROUNDS:
        return (
            MENU_BACKGROUNDS,
            assets.menu_background_surfaces,
            state.unlocked_menu_backgrounds,
            state.selected_menu_background
        )

    if state.customize_category == CUSTOMIZE_FELTS:
        return (
            FELTS,
            assets.felt_surfaces,
            state.unlocked_felts,
            state.selected_felt
        )

    if state.customize_category == CUSTOMIZE_TITLES:
        return (
            TITLES,
            assets.title_surfaces,
            state.unlocked_titles,
            state.selected_title
        )

    return (
        cursors.cursor_cosmetics,
        cursors.cursor_preview_surfaces,
        cursors.unlocked_cursors,
        state.selected_cursor
    )


def get_customize_asset_ids():
    asset_data, _, _, _ = (
        get_customize_data()
    )

    return sorted(
        asset_data.keys(),
        key=lambda asset_id: (
            asset_data[
                asset_id
            ].get(
                "order",
                9999
            )
        )
    )


def get_customize_page_count():
    asset_ids = (
        get_customize_asset_ids()
    )

    if not asset_ids:
        return 1

    return max(
        1,
        (
            len(asset_ids)
            + CUSTOMIZE_ITEMS_PER_PAGE
            - 1
        )
        // CUSTOMIZE_ITEMS_PER_PAGE
    )


def equip_customize_item(asset_id):

    get_customize_data()
    if not cosmetic_art_available(asset_id):
        return

    if state.customize_category == CUSTOMIZE_BACKGROUNDS:
        if asset_id not in state.unlocked_menu_backgrounds:
            return

        state.selected_menu_background = asset_id

    elif state.customize_category == CUSTOMIZE_FELTS:
        if asset_id not in state.unlocked_felts:
            return

        state.selected_felt = asset_id

        table.sync_selected_cosmetics()

    elif state.customize_category == CUSTOMIZE_TITLES:
        if asset_id not in state.unlocked_titles:
            return

        state.selected_title = asset_id

    elif state.customize_category == CUSTOMIZE_CURSORS:
        if asset_id not in cursors.unlocked_cursors:
            return

        state.selected_cursor = asset_id
        cursors.apply_selected_cursor()

# ==================================================
# CUSTOMIZATION MENU
# ==================================================

def draw_customize_menu():
    panels.draw_submenu_background(
        overlay_alpha=115
    )

    # ----------------------------
    # Title
    # ----------------------------

    title = fonts.options_title_font.render(
        "CUSTOMIZE",
        True,
        (
            255,
            255,
            255
        )
    )

    title_rect = title.get_rect(
        center=(
            BASE_WIDTH // 2,
            65
        )
    )

    window.game_surface.blit(
        title,
        title_rect
    )

    # ----------------------------
    # Category tabs
    # ----------------------------

    buttons.draw_menu_button(
        customize_backgrounds_rect,
        "Backgrounds",
        state.game_mouse_pos,
        selected=(
                state.customize_category
                == CUSTOMIZE_BACKGROUNDS
        ),
        font=fonts.difficulty_detail_font
    )

    buttons.draw_menu_button(
        customize_felts_rect,
        "Felts",
        state.game_mouse_pos,
        selected=(
                state.customize_category
                == CUSTOMIZE_FELTS
        ),
        font=fonts.difficulty_detail_font
    )

    buttons.draw_menu_button(
        customize_titles_rect,
        "Titles",
        state.game_mouse_pos,
        selected=(
                state.customize_category
                == CUSTOMIZE_TITLES
        ),
        font=fonts.difficulty_detail_font
    )

    buttons.draw_menu_button(
        customize_cursors_rect,
        "Cursors",
        state.game_mouse_pos,
        selected=(
                state.customize_category
                == CUSTOMIZE_CURSORS
        ),
        font=fonts.difficulty_detail_font
    )

    # ----------------------------
    # Player progression
    # ----------------------------

    level_text = fonts.option_value_font.render(
        f"Level {state.player_level}",
        True,
        (
            255,
            255,
            255
        )
    )

    window.game_surface.blit(
        level_text,
        (
            1050,
            40
        )
    )

    if state.player_xp_to_next is not None:
        xp_text_string = (
            f"XP {state.player_xp} / "
            f"{state.player_xp_to_next}"
        )
    else:
        xp_text_string = (
            f"XP {state.player_xp} / MAX"
        )

    xp_text = fonts.option_value_font.render(
        xp_text_string,
        True,
        (
            255,
            255,
            255
        )
    )

    window.game_surface.blit(
        xp_text,
        (
            1050,
            70
        )
    )

    # ----------------------------
    # Current category data
    # ----------------------------

    (
        asset_data,
        surface_data,
        unlocked_ids,
        selected_id
    ) = get_customize_data()

    asset_ids = get_customize_asset_ids()

    start_index = (
        state.customize_page
        * CUSTOMIZE_ITEMS_PER_PAGE
    )

    end_index = (
        start_index
        + CUSTOMIZE_ITEMS_PER_PAGE
    )

    visible_ids = asset_ids[
        start_index:end_index
    ]

    # ----------------------------
    # Item cards
    # ----------------------------

    for index, rect in enumerate(
        customize_item_rects
    ):
        pygame.draw.rect(
            window.game_surface,
            (
                35,
                85,
                60
            ),
            rect
        )

        pygame.draw.rect(
            window.game_surface,
            (
                180,
                180,
                180
            ),
            rect,
            2
        )

        if index >= len(
            visible_ids
        ):
            continue

        asset_id = visible_ids[index]

        data = asset_data[
            asset_id
        ]

        display_name = data[
            "name"
        ]

        unlocked = (
            asset_id
            in unlocked_ids
        )

        selected = (
            asset_id
            == selected_id
        )

        # ------------------------
        # Selected outline
        # ------------------------

        if selected:
            pygame.draw.rect(
                window.game_surface,
                (
                    255,
                    215,
                    0
                ),
                rect,
                5
            )

        # ------------------------
        # Unlocked preview
        # ------------------------

        if unlocked and cosmetic_art_available(asset_id):
            source_surface = (
                surface_data[
                    asset_id
                ]
            )

            if state.customize_category == CUSTOMIZE_CURSORS:
                preview = source_surface
            else:
                preview = (
                    images.scale_surface_to_fit(
                        source_surface,
                        rect.width - 30,
                        rect.height - 60
                    )
                )

            preview_rect = (
                preview.get_rect(
                    center=(
                        rect.centerx,
                        rect.centery - 12
                    )
                )
            )

            window.game_surface.blit(
                preview,
                preview_rect
            )

        # ------------------------
        # Locked placeholder
        # ------------------------

        else:
            lock_rect = pygame.Rect(
                rect.x + 20,
                rect.y + 20,
                rect.width - 40,
                rect.height - 70
            )

            pygame.draw.rect(
                window.game_surface,
                (
                    75,
                    75,
                    75
                ),
                lock_rect
            )

            locked_text = (
                fonts.option_value_font.render(
                    "ARTWORK UNAVAILABLE" if unlocked else "LOCKED",
                    True,
                    (
                        160,
                        160,
                        160
                    )
                )
            )

            locked_rect = (
                locked_text.get_rect(
                    center=lock_rect.center
                )
            )

            window.game_surface.blit(
                locked_text,
                locked_rect
            )
            kind = {CUSTOMIZE_BACKGROUNDS: "backgrounds", CUSTOMIZE_FELTS: "felts", CUSTOMIZE_TITLES: "titles"}.get(state.customize_category, "cursors")
            requirement = os.path.basename(data.get("path", "")) if unlocked else lock_reason(asset_id, data, kind, LEVEL_UNLOCKS, ACHIEVEMENT_DEFINITIONS)
            reason_font = ui_text.get_font(None, 23)
            words, rows = requirement.split(), [""]
            for word in words:
                trial = (rows[-1] + " " + word).strip()
                if reason_font.size(trial)[0] > lock_rect.width - 16:
                    rows.append(word)
                else:
                    rows[-1] = trial
            progress_text = "Add or re-save this PNG" if unlocked else rating_lock_progress(data, state.career_ratings)
            if progress_text:
                rows.append(progress_text)
            # Centre the full lock explanation inside its preview area.
            locked_rect.centery = lock_rect.centery - max(0, len(rows)-1)*11
            pygame.draw.rect(window.game_surface, (75, 75, 75), lock_rect)
            window.game_surface.blit(locked_text, locked_rect)
            for row_index, row in enumerate(rows):
                label = reason_font.render(row, True, (230, 230, 230))
                window.game_surface.blit(label, label.get_rect(midtop=(lock_rect.centerx, locked_rect.bottom + 8 + 22 * row_index)))


        # ------------------------
        # Name
        # ------------------------

        name_surface = (
            fonts.option_value_font.render(
                display_name,
                True,
                (
                    255,
                    255,
                    255
                )
                if unlocked
                else (
                    130,
                    130,
                    130
                )
            )
        )

        name_rect = (
            name_surface.get_rect(
                center=(
                    rect.centerx,
                    rect.bottom - 22
                )
            )
        )

        window.game_surface.blit(
            name_surface,
            name_rect
        )
        if cosmetic_art_available(asset_id) and asset_id in surface_data:
            buttons.draw_menu_button(preview_button_rect(rect), "Preview", state.game_mouse_pos,
                                     font=ui_text.get_font(None, 22))

    # ----------------------------
    # Page controls
    # ----------------------------

    page_count = (
        get_customize_page_count()
    )

    buttons.draw_menu_button(
        customize_prev_rect,
        "Previous",
        state.game_mouse_pos,
        font=fonts.difficulty_detail_font
    )

    buttons.draw_menu_button(
        customize_next_rect,
        "Next",
        state.game_mouse_pos,
        font=fonts.difficulty_detail_font
    )

    buttons.draw_menu_button(
        customize_back_rect,
        "Return",
        state.game_mouse_pos,
        font=fonts.difficulty_detail_font
    )

    page_text = (
        fonts.option_value_font.render(
            (
                f"Page "
                f"{state.customize_page + 1}"
                f" / {page_count}"
            ),
            True,
            (
                255,
                255,
                255
            )
        )
    )

    page_rect = (
        page_text.get_rect(
            center=(
                BASE_WIDTH // 2,
                645
            )
        )
    )

    window.game_surface.blit(
        page_text,
        page_rect
    )


def handle_event(event):
    """Old main-loop event branch for STATE_CUSTOMIZE."""
    if _ui_state._preview is not None:
        handle_preview_event(event)
        return

    if (
            event.type
            == pygame.MOUSEBUTTONDOWN
            and event.button == 1
    ):

        # ----------------------------
        # Category tabs
        # ----------------------------

        if customize_backgrounds_rect.collidepoint(
                state.game_mouse_pos
        ):
            sounds.audio.play_sound(
                "button_click"
            )

            state.customize_category = CUSTOMIZE_BACKGROUNDS

            state.customize_page = 0

        elif customize_felts_rect.collidepoint(
                state.game_mouse_pos
        ):
            sounds.audio.play_sound(
                "button_click"
            )

            state.customize_category = (
                CUSTOMIZE_FELTS
            )

            state.customize_page = 0

        elif customize_titles_rect.collidepoint(
                state.game_mouse_pos
        ):
            sounds.audio.play_sound(
                "button_click"
            )

            state.customize_category = (
                CUSTOMIZE_TITLES
            )

            state.customize_page = 0

        elif customize_cursors_rect.collidepoint(
                state.game_mouse_pos
        ):
            sounds.audio.play_sound(
                "button_click"
            )

            state.customize_category = (
                CUSTOMIZE_CURSORS
            )

            state.customize_page = 0

        # ----------------------------
        # Previous page
        # ----------------------------

        elif customize_prev_rect.collidepoint(
                state.game_mouse_pos
        ):
            if state.customize_page > 0:
                sounds.audio.play_sound(
                    "button_click"
                )

                state.customize_page -= 1

        # ----------------------------
        # Next page
        # ----------------------------

        elif customize_next_rect.collidepoint(
                state.game_mouse_pos
        ):
            page_count = (
                get_customize_page_count()
            )

            if (
                    state.customize_page
                    < page_count - 1
            ):
                sounds.audio.play_sound(
                    "button_click"
                )

                state.customize_page += 1

        # ----------------------------
        # Back
        # ----------------------------

        elif customize_back_rect.collidepoint(
                state.game_mouse_pos
        ):
            sounds.audio.play_sound(
                "button_click"
            )

            if state.customize_return_state == state_names.STATE_CAREER_HUB:
                career_saving.save_career_from_hub()
            state.current_state = state.customize_return_state

        # ----------------------------
        # Cosmetic items
        # ----------------------------

        else:
            asset_ids = (
                get_customize_asset_ids()
            )

            start_index = (
                    state.customize_page
                    * CUSTOMIZE_ITEMS_PER_PAGE
            )

            visible_ids = asset_ids[
                start_index:
                start_index
                + CUSTOMIZE_ITEMS_PER_PAGE
            ]

            for item_index, item_rect in enumerate(
                    customize_item_rects
            ):
                if item_index >= len(
                        visible_ids
                ):
                    break

                if item_rect.collidepoint(
                        state.game_mouse_pos
                ):
                    if preview_button_rect(item_rect).collidepoint(state.game_mouse_pos):
                        open_preview(visible_ids[item_index])
                        sounds.audio.play_sound("button_click")
                        break
                    state.asset_id = (
                        visible_ids[item_index]
                    )

                    (
                        _,
                        _,
                        unlocked_ids,
                        _
                    ) = get_customize_data()

                    if state.asset_id in unlocked_ids:
                        sounds.audio.play_sound(
                            "button_click"
                        )

                        equip_customize_item(
                            state.asset_id
                        )

                    break


def draw():
    """Old draw-chain branch for STATE_CUSTOMIZE."""

    if _ui_state._preview is not None:
        draw_preview()
    else:
        draw_customize_menu()
