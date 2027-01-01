from __future__ import annotations
from solitaireplus.app import paths

import os
import pygame
from solitaireplus.ui.layout_text import draw_pair, render_fitted, wrapped_lines

from solitaireplus.profile.achievements import (
    ACHIEVEMENT_DEFINITIONS,
    get_progress_text,
    get_unlock_count,
)
from solitaireplus.app import state
from solitaireplus.app import state_names
from solitaireplus.app.lazy import lazy
window = lazy("solitaireplus.app.window")
sounds = lazy("solitaireplus.app.sounds")
panels = lazy("solitaireplus.ui.panels")
fonts = lazy("solitaireplus.app.fonts")
buttons = lazy("solitaireplus.ui.buttons")


BACK_RECT = pygame.Rect(1060, 680, 240, 50)
GRID_RECT = pygame.Rect(64, 176, 1238, 470)
CARD_W = 400
CARD_H = 144
CARD_GAP_X = 18
CARD_GAP_Y = 16
COLUMNS = 3
SCROLL_STEP = CARD_H + CARD_GAP_Y
SCROLLBAR_RECT = pygame.Rect(GRID_RECT.right + 10, GRID_RECT.top, 18, GRID_RECT.height)

_scrollbar_drag = {"offset": None}

_asset_cache = {}


def _load_optional(path):
    if path in _asset_cache:
        return _asset_cache[path]
    resolved = paths.resolve(path) if path else None
    if not path or not os.path.exists(resolved):
        _asset_cache[path] = None
        return None
    try:
        surface = pygame.image.load(resolved).convert_alpha()
    except (pygame.error, OSError):
        surface = None
    _asset_cache[path] = surface
    return surface


def _fit(surface, max_size):
    if surface is None:
        return None
    width, height = surface.get_size()
    if width <= 0 or height <= 0:
        return surface
    scale = min(max_size[0] / width, max_size[1] / height)
    size = (max(1, int(width * scale)), max(1, int(height * scale)))
    return pygame.transform.smoothscale(surface, size)


def get_max_scroll():
    rows = (len(ACHIEVEMENT_DEFINITIONS) + COLUMNS - 1) // COLUMNS
    content_height = rows * CARD_H + max(0, rows - 1) * CARD_GAP_Y
    return max(0, content_height - GRID_RECT.height)


def clamp_scroll(value):
    return max(0, min(int(value), get_max_scroll()))


def scrollbar_thumb_rect(scroll_y):
    """Scrollbar thumb represents the visible share of the full list."""
    maximum = get_max_scroll()
    if maximum <= 0:
        return None
    inner = SCROLLBAR_RECT.inflate(-6, -6)
    height = max(30, round(inner.height * GRID_RECT.height / (GRID_RECT.height + maximum)))
    travel = inner.height - height
    y = inner.top + round(travel * clamp_scroll(scroll_y) / maximum)
    return pygame.Rect(inner.x, y, inner.width, height)


def scrollbar_scroll_at(y, offset):
    """Convert a dragged thumb top back to an exact clamped scroll value."""
    first = scrollbar_thumb_rect(0)
    if first is None:
        return 0
    inner = SCROLLBAR_RECT.inflate(-6, -6)
    travel = inner.height - first.height
    if travel <= 0:
        return 0
    return clamp_scroll(round((y - offset - inner.top) * get_max_scroll() / travel))


def draw_scrollbar(game_surface, mouse_pos, scroll_y):
    thumb = scrollbar_thumb_rect(scroll_y)
    if thumb is None:
        return
    pygame.draw.rect(game_surface, (24, 29, 34), SCROLLBAR_RECT, border_radius=9)
    pygame.draw.rect(game_surface, (126, 131, 137), SCROLLBAR_RECT, 1, border_radius=9)
    active = _scrollbar_drag["offset"] is not None or (
        mouse_pos is not None and SCROLLBAR_RECT.collidepoint(mouse_pos)
    )
    color = (245, 216, 133) if active else (205, 175, 97)
    pygame.draw.rect(game_surface, color, thumb, border_radius=6)


def draw_achievements_screen(
        game_surface,
        mouse_pos,
        state,
        scroll_y,
        draw_submenu_background,
        draw_submenu_title,
        draw_menu_button,
        options_title_font,
        option_label_font,
        difficulty_detail_font,
):
    scroll_y = clamp_scroll(scroll_y)
    background = _load_optional(str(paths.asset("achievements/background.png")))
    if background is not None:
        game_surface.blit(
            pygame.transform.smoothscale(background, game_surface.get_size()),
            (0, 0),
        )
        veil = pygame.Surface(game_surface.get_size(), pygame.SRCALPHA)
        veil.fill((8, 10, 14, 74))
        game_surface.blit(veil, (0, 0))
    else:
        draw_submenu_background(overlay_alpha=150)

    title = _load_optional(str(paths.asset("achievements/title.png")))
    if title is not None:
        title = _fit(title, (520, 125))
        game_surface.blit(title, title.get_rect(center=(683, 75)))
    else:
        draw_submenu_title("ACHIEVEMENTS", y=45, width=500)

    unlocked = set((state or {}).get("unlocked", []))
    count = get_unlock_count(state)
    counter = option_label_font.render(
        f"{count} / {len(ACHIEVEMENT_DEFINITIONS)} unlocked",
        True,
        (230, 225, 205),
    )
    game_surface.blit(counter, counter.get_rect(center=(683, 142)))

    clip_before = game_surface.get_clip()
    game_surface.set_clip(GRID_RECT)

    for index, definition in enumerate(ACHIEVEMENT_DEFINITIONS):
        row = index // COLUMNS
        col = index % COLUMNS
        x = GRID_RECT.x + col * (CARD_W + CARD_GAP_X)
        y = GRID_RECT.y + row * (CARD_H + CARD_GAP_Y) - scroll_y
        rect = pygame.Rect(x, y, CARD_W, CARD_H)
        if rect.bottom < GRID_RECT.top or rect.top > GRID_RECT.bottom:
            continue

        is_unlocked = definition["id"] in unlocked
        panel = pygame.Surface(rect.size, pygame.SRCALPHA)
        # The fill and border must have identical rounded corners.
        fill = (24, 29, 34, 235) if is_unlocked else (21, 23, 26, 220)
        pygame.draw.rect(panel, fill, panel.get_rect(), border_radius=9)
        border = (215, 177, 80) if is_unlocked else (102, 106, 111)
        pygame.draw.rect(panel, border, panel.get_rect(), 2, border_radius=9)
        game_surface.blit(panel, rect.topleft)

        icon_rect = pygame.Rect(rect.x + 12, rect.y + 15, 78, 78)
        icon = _load_optional(definition.get("icon"))
        if is_unlocked and icon is not None:
            icon = _fit(icon, icon_rect.size)
            game_surface.blit(icon, icon.get_rect(center=icon_rect.center))
        elif definition.get("secret") and not is_unlocked:
            pygame.draw.rect(game_surface, (48, 50, 54), icon_rect, border_radius=7)
            question = options_title_font.render("?", True, (205, 205, 205))
            game_surface.blit(question, question.get_rect(center=icon_rect.center))
        elif icon is not None:
            icon = _fit(icon, icon_rect.size)
            gray = icon.copy()
            gray.fill((115, 115, 115, 255), special_flags=pygame.BLEND_RGBA_MULT)
            game_surface.blit(gray, gray.get_rect(center=icon_rect.center))
        else:
            pygame.draw.rect(game_surface, (50, 53, 58), icon_rect, border_radius=7)

        title_text = definition["title"] if is_unlocked or not definition.get("secret") else "Secret Achievement"
        # Three wider cards allow normal-size titles and more readable wrapping.
        text_x = rect.x + 102
        text_width = rect.right - 12 - text_x
        title_surface = render_fitted(
            option_label_font, title_text,
            (245, 232, 190) if is_unlocked else (190, 193, 198),
            text_width, 30,
        )
        game_surface.blit(title_surface, title_surface.get_rect(midleft=(text_x, rect.y + 28)))

        description = definition.get("description", "")
        if definition.get("secret") and not is_unlocked:
            description = definition.get("locked_description", "Secret achievement.")

        for line_index, line_text in enumerate(wrapped_lines(difficulty_detail_font, description, text_width, 3)):
            text = render_fitted(difficulty_detail_font, line_text, (204, 207, 212), text_width, 19)
            game_surface.blit(text, text.get_rect(midleft=(text_x, rect.y + 52 + line_index * 19)))

        # A dedicated footer keeps the category and progress from ever colliding.
        footer = pygame.Rect(rect.x + 13, rect.bottom - 30, rect.width - 26, 22)
        pygame.draw.line(game_surface, (75, 79, 84),
                         (footer.left, footer.top - 4), (footer.right, footer.top - 4))
        progress = "UNLOCKED" if is_unlocked else get_progress_text(definition, state)
        draw_pair(game_surface, difficulty_detail_font, definition.get("category", ""),
                  progress, footer, label_width=138, color=(120, 175, 215),
                  value_color=(232, 193, 86) if is_unlocked else (158, 164, 172))

    game_surface.set_clip(clip_before)

    if get_max_scroll() > 0:
        draw_scrollbar(game_surface, mouse_pos, scroll_y)
        scroll_hint = difficulty_detail_font.render(
            "Mouse wheel or drag scrollbar",
            True,
            (175, 178, 184),
        )
        game_surface.blit(scroll_hint, (72, 695))

    back_image = _load_optional(str(paths.asset("achievements/back.png")))
    if back_image is not None:
        button = pygame.transform.smoothscale(back_image, BACK_RECT.size)
        if mouse_pos is not None and BACK_RECT.collidepoint(mouse_pos):
            bright = button.copy()
            bright.fill((118, 118, 118, 255), special_flags=pygame.BLEND_RGBA_MULT)
            game_surface.blit(bright, BACK_RECT)
        else:
            game_surface.blit(button, BACK_RECT)
    else:
        draw_menu_button(BACK_RECT, "Back", mouse_pos, font=difficulty_detail_font)


def draw_achievement_popup(
        game_surface,
        definition,
        elapsed_ms,
        fan_reward=0,
        cosmetic_label="",
        option_label_font=None,
        difficulty_detail_font=None,
):
    if not definition:
        return

    duration = 4400
    if elapsed_ms >= duration:
        return

    fade_start = 3500
    alpha = 255
    if elapsed_ms > fade_start:
        alpha = int(255 * max(0.0, (duration - elapsed_ms) / (duration - fade_start)))

    frame_rect = pygame.Rect(790, 28, 540, 154)
    frame = _load_optional(str(paths.asset("achievements/unlock_frame.png")))
    if frame is not None:
        frame = pygame.transform.smoothscale(frame, frame_rect.size)
        frame.set_alpha(alpha)
        game_surface.blit(frame, frame_rect)
    else:
        panel = pygame.Surface(frame_rect.size, pygame.SRCALPHA)
        panel.fill((17, 20, 24, min(alpha, 238)))
        pygame.draw.rect(panel, (225, 181, 66, alpha), panel.get_rect(), 3, border_radius=12)
        game_surface.blit(panel, frame_rect)

    icon = _load_optional(definition.get("icon"))
    icon_rect = pygame.Rect(frame_rect.x + 18, frame_rect.y + 27, 96, 96)
    if icon is not None:
        icon = _fit(icon, icon_rect.size)
        icon.set_alpha(alpha)
        game_surface.blit(icon, icon.get_rect(center=icon_rect.center))

    if option_label_font is None or difficulty_detail_font is None:
        return

    lines = [
        ("ACHIEVEMENT UNLOCKED", option_label_font, (245, 202, 78)),
        (definition.get("title", "Achievement"), option_label_font, (248, 248, 245)),
    ]
    if fan_reward:
        lines.append((f"+{fan_reward:,} Fans", difficulty_detail_font, (150, 220, 166)))
    if cosmetic_label:
        lines.append((f"Reward: {cosmetic_label}", difficulty_detail_font, (207, 207, 220)))

    y = frame_rect.y + 14
    text_width = frame_rect.right - 14 - (frame_rect.x + 132)
    for index, (text, font, color) in enumerate(lines):
        height = 27 if index < 2 else 21
        surface = render_fitted(font, text, color, text_width, height)
        surface.set_alpha(alpha)
        game_surface.blit(surface, surface.get_rect(midleft=(frame_rect.x + 132, y + height // 2)))
        y += height + 4


ACHIEVEMENTS_BACK_RECT = BACK_RECT
clamp_achievements_scroll = clamp_scroll

def leave():
    _scrollbar_drag["offset"] = None


def handle_event(event):
    """Wheel, keyboard and draggable scrollbar in game coordinates."""
    if event.type in (pygame.WINDOWFOCUSLOST, pygame.WINDOWLEAVE):
        leave()
        return

    if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
        leave()
        return

    if event.type == pygame.MOUSEWHEEL:
        state.achievements_scroll_y = clamp_scroll(state.achievements_scroll_y - event.y * 78)
        return

    if event.type == pygame.KEYDOWN:
        if event.key == pygame.K_HOME:
            state.achievements_scroll_y = 0
        elif event.key == pygame.K_END:
            state.achievements_scroll_y = get_max_scroll()
        elif event.key in (pygame.K_UP, pygame.K_DOWN, pygame.K_PAGEUP, pygame.K_PAGEDOWN):
            distance = GRID_RECT.height if event.key in (pygame.K_PAGEUP, pygame.K_PAGEDOWN) else 78
            direction = -1 if event.key in (pygame.K_UP, pygame.K_PAGEUP) else 1
            state.achievements_scroll_y = clamp_scroll(state.achievements_scroll_y + direction * distance)
        return

    pos = state.game_mouse_pos
    if event.type == pygame.MOUSEMOTION and _scrollbar_drag["offset"] is not None:
        if not event.buttons[0]:
            leave()
        elif pos is not None:
            state.achievements_scroll_y = scrollbar_scroll_at(pos[1], _scrollbar_drag["offset"])
        return

    if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1 or pos is None:
        return

    if ACHIEVEMENTS_BACK_RECT.collidepoint(pos):
        leave()
        sounds.audio.play_sound("button_click")
        state.current_state = state_names.STATE_MENU
        return

    thumb = scrollbar_thumb_rect(state.achievements_scroll_y)
    if thumb is not None and SCROLLBAR_RECT.collidepoint(pos):
        if thumb.top <= pos[1] < thumb.bottom:
            _scrollbar_drag["offset"] = pos[1] - thumb.top
        else:
            # Clicking the track jumps to the clicked location and permits dragging.
            _scrollbar_drag["offset"] = thumb.height // 2
            state.achievements_scroll_y = scrollbar_scroll_at(pos[1], _scrollbar_drag["offset"])


def draw():
    """Old draw-chain branch for STATE_ACHIEVEMENTS."""

    draw_achievements_screen(
        window.game_surface,
        state.game_mouse_pos,
        state.achievement_state,
        state.achievements_scroll_y,
        panels.draw_submenu_background,
        panels.draw_submenu_title,
        buttons.draw_menu_button,
        fonts.options_title_font,
        fonts.option_label_font,
        fonts.difficulty_detail_font,
    )
