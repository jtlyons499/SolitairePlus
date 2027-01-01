"""Wild West Hold'em first visible saloon HUD.

Reusable pygame overlay that draws on top of the existing Hold'em table.
Not yet wired into calendar or gameplay; caller explicitly supplies a view.
"""
from __future__ import annotations


def draw_saloon_hud(surface, view, *, pygame_module=None):
    """Draw social status in the top-right of a pygame Surface.

    Returns the panel rectangle. No input handling or career-state changes.
    """
    if pygame_module is None:
        import pygame as pygame_module
    pg = pygame_module
    w, h = surface.get_size()
    scale = min(w / 1280.0, h / 720.0)
    panel_w = max(220, round(290 * scale))
    panel_h = max(155, round(210 * scale))
    x = max(8, w - panel_w - 18)
    y = max(8, round(20 * scale))
    rect = pg.Rect(x, y, panel_w, panel_h)
    overlay = pg.Surface((panel_w, panel_h), pg.SRCALPHA)
    overlay.fill((27, 19, 13, 220))
    pg.draw.rect(overlay, (176, 132, 74, 240), overlay.get_rect(), max(1, round(2 * scale)), border_radius=8)
    surface.blit(overlay, rect.topleft)
    font = pg.font.Font(None, max(18, round(24 * scale)))
    small = pg.font.Font(None, max(14, round(19 * scale)))
    def label(text, py, color=(237, 213, 169), *, big=False):
        image = (font if big else small).render(str(text), True, color)
        surface.blit(image, (x + 14, y + py))
    label("WILD WEST HOLD'EM", 12, big=True)
    label(f"Outlaws remaining: {view.survivors}", 41)
    label(f"Table tension: {view.table_tension}/100", 63)
    for idx, (name, value, color) in enumerate((
        ("TRUST", view.player_trust, (83, 165, 107)),
        ("MISTAKES", view.player_mistakes, (202, 84, 73)),
    )):
        yy = y + 94 + idx * 43
        label(f"{name}  {value}/100", yy - y)
        bar = pg.Rect(x + 14, yy + 22, panel_w - 28, 8)
        pg.draw.rect(surface, (73, 60, 46), bar, border_radius=3)
        filled = bar.copy()
        filled.width = round(bar.width * max(0, min(100, value)) / 100)
        if filled.width:
            pg.draw.rect(surface, color, filled, border_radius=3)
    return rect
