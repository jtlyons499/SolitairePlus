"""Polished Wild West-only overlays on the unchanged production Hold'em table.

Coordinates are in the game's fixed 1366x768 logical surface, independent of
window scaling. All text and buttons use the standard production poker widgets.
"""
from __future__ import annotations
import pygame

from solitaireplus.games.poker.holdem_ui_state import get_holdem_fonts
from solitaireplus.games.poker.holdem_ui_widgets import (
    draw_holdem_glossy_button, draw_modern_button, draw_translucent_panel,
)
from solitaireplus.games.poker.wild_west_saloon import ACTIONS
from solitaireplus.games.poker.wild_west_reactions import DISPOSITIONS, Disposition

FOLD_RECT = pygame.Rect(940, 622, 88, 40)
CHECK_RECT = pygame.Rect(1034, 622, 82, 40)
CALL_RECT = pygame.Rect(1122, 622, 88, 40)
RAISE_RECT = pygame.Rect(1216, 622, 113, 40)
SALOON_TALK_RECT = pygame.Rect(220, 620, 110, 28)
CHAT_PANEL = pygame.Rect(205, 190, 395, 400)
CHAT_CLOSE = pygame.Rect(CHAT_PANEL.right - 34, CHAT_PANEL.y + 8, 24, 24)
CHAT_TARGET_RECTS = tuple(pygame.Rect(CHAT_PANEL.x + 11 + i * 96, CHAT_PANEL.y + 75, 89, 31)
                          for i in range(4))
CHAT_ACTION_RECTS = tuple(pygame.Rect(CHAT_PANEL.x + 12 + (i % 2) * 186,
                                     CHAT_PANEL.y + 119 + (i // 2) * 43, 174, 35)
                          for i in range(len(ACTIONS)))
HUD_RECT = pygame.Rect(17, 8, 520, 79)
DRAW_PANEL = pygame.Rect(315, 194, 736, 369)
DRAW_CONFIRM_RECT = pygame.Rect(432, 486, 226, 49)
DRAW_CANCEL_RECT = pygame.Rect(710, 486, 226, 49)
RELOAD_RECT = pygame.Rect(CHAT_PANEL.x+13, CHAT_PANEL.bottom-61, 177, 31)
PORTRAIT_RECTS = tuple(pygame.Rect(x - 52, y, 72, 72)
                       for x, y in ((180,325), (450,120), (900,120), (1090,325)))


def get_action_at(pos):
    if pos is None:
        return None
    for key, rect in (('fold', FOLD_RECT), ('check', CHECK_RECT), ('call', CALL_RECT), ('raise', RAISE_RECT)):
        if rect.collidepoint(pos):
            return key
    return None


def get_chat_at(pos, target_index=0):
    """One centralized hit map; chat popup blocks clicks behind it."""
    if pos is None or not CHAT_PANEL.collidepoint(pos):
        return None
    if CHAT_CLOSE.collidepoint(pos):
        return ('close', None)
    if RELOAD_RECT.collidepoint(pos):
        return ('reload', None)
    for idx, rect in enumerate(CHAT_TARGET_RECTS):
        if rect.collidepoint(pos):
            return ('target', idx)
    for idx, rect in enumerate(CHAT_ACTION_RECTS):
        if rect.collidepoint(pos):
            return ('action', ACTIONS[idx].key)
    return ('inside', None)


def _text(surface, text, x, y, *, color=(237, 224, 192), size='small'):
    img = get_holdem_fonts()[size].render(text, True, color)
    surface.blit(img, (x, y))


def _bar(surface, x, y, w, value, color):
    rect = pygame.Rect(x, y, w, 7)
    pygame.draw.rect(surface, (63, 65, 67), rect, border_radius=3)
    value = max(0, min(100, value))
    if value:
        pygame.draw.rect(surface, color, (x, y, round(w * value / 100), 7), border_radius=3)


def _wrap(text, font, width, max_lines=None):
    """Word-wrap at native font resolution. Never squash to unreadable size."""
    words = str(text).split()
    lines = []
    current = ''
    for word in words:
        trial = (current + ' ' + word).strip()
        if font.size(trial)[0] <= width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
            while font.size(current)[0] > width and len(current) > 1:
                split = len(current) - 1
                while split > 1 and font.size(current[:split])[0] > width:
                    split -= 1
                lines.append(current[:split]); current = current[split:]
    if current:
        lines.append(current)
    return lines if max_lines is None else lines[:max_lines]


def draw_status(surface, table, status, mouse, reputation=None):
    social = table.controller.social
    player = social.participants[table.controller.player_id]
    draw_translucent_panel(surface, HUD_RECT, (20, 24, 26, 235),
                           border_color=(195, 146, 78), border_width=2, radius=10)
    _text(surface, 'WILD WEST  |  SALOON', 29, 15, color=(250, 204, 126))
    live = len(social.surviving_ids())
    _text(surface, f'{live} OUTLAWS', 434, 17, color=(228, 226, 215), size='tiny')
    for idx, (label, value, color) in enumerate((
        ('TRUST', player.trust, (99, 172, 119)),
        ('BLUNDERS', player.mistakes, (209, 91, 74)),
        ('TENSION', social.tension, (218, 160, 85)),
    )):
        x = 29 + idx * 165
        _text(surface, label, x, 39, size='tiny')
        digits = get_holdem_fonts()['tiny'].render(f'{value:3d}', True, (237, 224, 192))
        surface.blit(digits, (x + 136 - digits.get_width(), 40))
        _bar(surface, x, 64, 135, value, color)

    # Suppress production poker's XP/cashout information on Wild West only.
    pygame.draw.rect(surface, (24, 28, 34), pygame.Rect(17, 543, 480, 34), border_radius=6)
    if reputation is not None:
        recovery = ('  |  RECOVERING' if getattr(reputation,'recover_until_hand',0) >= table.engine.hand_number else '')
        desc = f'NOTORIETY {reputation.notoriety}   |   AMMO {reputation.rounds}/6{recovery}'
    else:
        desc = 'WILD WEST  |  Independent stakes'
    _text(surface, desc, 26, 552, color=(217, 196, 156), size='small')
    if status:
        box = pygame.Rect(548, 10, 527, 61)
        draw_translucent_panel(surface, box, (17, 23, 28, 220),
                               border_color=(145, 117, 75), border_width=1, radius=9)
        for i, line in enumerate(_wrap(status, get_holdem_fonts()['small'], box.width - 28, 2)):
            _text(surface, line, box.x + 14, box.y + 9 + i * 23, size='small')


def draw_wild_west_chat_text(surface, messages, scroll=0, cache=None):
    """Readable wrapped history over the native Chat panel body (not its tabs)."""
    inner = pygame.Rect(30, 658, 386, 80)
    pygame.draw.rect(surface, (3, 6, 8), inner, border_radius=6)
    font = get_holdem_fonts()['small']
    signature = (len(messages), messages[-1] if messages else None)
    if cache is not None and cache.chat_signature == signature:
        rows = cache.chat_render_rows
    else:
        rows = []
        for message in messages[-90:]:
            rows.extend(_wrap(message, font, inner.width - 22))
        if cache is not None:
            cache.chat_signature = signature
            cache.chat_render_rows = rows
    # Scroll measured in visual lines, not unwrapped messages.
    scroll = min(max(0, int(scroll)), max(0, len(rows) - 4))
    end = max(0, len(rows) - scroll)
    visible = rows[max(0, end-4):end] or ['No saloon talk yet.']
    for i, line in enumerate(visible):
        img = font.render(line, True, (244, 240, 229))
        surface.blit(img, (inner.x + 9, inner.y + 5 + i * 19))
    return max(0, len(rows) - 4)

def draw_betting_row(surface, game, mouse):
    # Completely cover normal combined CHECK/CALL action row, then draw the
    # Wild West-specific four-button row with the same production widgets.
    pygame.draw.rect(surface, (9, 19, 20), pygame.Rect(937, 619, 395, 46), border_radius=8)
    font = get_holdem_fonts()['small']
    can_act = game.can_player_act_now()
    due = game.get_player_amount_to_call()
    amount = min(due, game.player_stack)
    from solitaireplus.games.poker.holdem_ui_controls import get_holdem_bet_amount
    wager = get_holdem_bet_amount(game)
    can_raise = game.can_player_raise()
    all_in_call = due >= game.player_stack and due > 0
    label = 'ALL IN' if all_in_call or wager >= (
        game.get_player_maximum_raise_to() if game.current_bet > 0 else game.player_stack
    ) else ('RAISE' if game.current_bet > 0 else 'BET')
    draw_modern_button(surface, FOLD_RECT, 'FOLD', mouse, font, enabled=can_act, accent_color=(185,45,45))
    # Check is deliberately clickable while facing a bet to create etiquette mistakes.
    draw_modern_button(surface, CHECK_RECT, 'CHECK', mouse, font, enabled=can_act,
                       accent_color=(112,93,53) if due else (157,137,56))
    draw_modern_button(surface, CALL_RECT, 'CALL' if due else 'CALL', mouse, font,
                       enabled=can_act, accent_color=(162,126,50))
    draw_modern_button(surface, RAISE_RECT, label, mouse, font,
                       enabled=can_act and (can_raise or all_in_call), accent_color=(45,125,80))


def draw_saloon_talk_button(surface, mouse, opened, enabled=True):
    draw_holdem_glossy_button(surface, SALOON_TALK_RECT, 'Quick Chat', mouse,
                              get_holdem_fonts()['small'], enabled=enabled, selected=opened)


def draw_dialogue_menu(surface, table, mouse, selected_target, available):
    if not table:
        return
    draw_translucent_panel(surface, CHAT_PANEL, (18, 27, 30, 247),
                           border_color=(219, 168, 93), border_width=2, radius=12)
    _text(surface, 'SALOON TALK', CHAT_PANEL.x + 15, CHAT_PANEL.y + 14,
          color=(255, 206, 134))
    _text(surface, 'X', CHAT_CLOSE.x + 6, CHAT_CLOSE.y + 3)
    _text(surface, 'Choose an outlaw, then your approach:', CHAT_PANEL.x + 14,
          CHAT_PANEL.y + 48, size='tiny')
    for idx, (npc, rect) in enumerate(zip(table.engine.npcs, CHAT_TARGET_RECTS)):
        name = npc.get('name', 'Outlaw').split()[0]
        active = not table.engine.npc_busted[idx]
        draw_holdem_glossy_button(surface, rect, name, mouse,
                                  get_holdem_fonts()['tiny'], enabled=active,
                                  selected=idx == selected_target)
    for action, rect in zip(ACTIONS, CHAT_ACTION_RECTS):
        draw_holdem_glossy_button(surface, rect, action.label, mouse,
                                  get_holdem_fonts()['small'], enabled=available)
    draw_holdem_glossy_button(surface, RELOAD_RECT, 'RELOAD REVOLVER', mouse,
                              get_holdem_fonts()['tiny'], enabled=available)
    _text(surface, '3 social moves per hand  |  NPCs remember', CHAT_PANEL.x + 14,
          CHAT_PANEL.bottom - 20, color=(196, 174, 135), size='tiny')


def draw_hover_distrust(surface, table, social_world, mouse, reputation=None):
    if mouse is None:
        return
    idx = next((idx for idx, rect in enumerate(PORTRAIT_RECTS)
                if rect.collidepoint(mouse) and idx < len(table.engine.npcs)), None)
    if idx is None:
        return
    npc = table.engine.npcs[idx]
    npc_id = table.controller.npc_ids[idx]
    outlaw = table.controller.social.participants[npc_id]
    disposition = DISPOSITIONS.get(npc_id, Disposition('Wary',1,1,1))
    distrust = outlaw.distrust.get(table.controller.player_id, 50)
    popup_w, popup_h = 270, 140
    x = min(surface.get_width() - popup_w - 8, mouse[0] + 22)
    y = min(surface.get_height() - popup_h - 8, mouse[1] + 18)
    popup = pygame.Rect(x, y, popup_w, popup_h)
    draw_translucent_panel(surface, popup, (23, 26, 27, 247),
                           border_color=(208, 161, 87), border_width=2, radius=9)
    _text(surface, npc.get('name', npc_id)[:22], x + 12, y + 9,
          color=(248, 217, 162))
    _text(surface, f'{disposition.name}  |  {"BUSTED" if not outlaw.alive else "At the table"}',
          x + 12, y + 31, size='tiny')
    _text(surface, f'Distrust of you: {distrust}/100', x + 12, y + 54, size='tiny')
    _bar(surface, x + 12, y + 75, 244, distrust, (218, 94, 83))
    if reputation is not None:
        personal = reputation.tension_with(npc_id)
        _text(surface, f'Personal tension: {personal}/100', x + 12, y + 87, size='tiny')
        _bar(surface, x+12, y+107, 244, personal, (220, 157, 79))
    # Relationship is directional, unlike the player's own mistake meter.
    others = [(target, social_world.relationship(npc_id, target)) for target in table.controller.npc_ids
              if target != npc_id]
    if others:
        other, relationship = min(others, key=lambda row: row[1])
        other_name = next((p.get('name', other).split()[0] for p in table.engine.npcs
                           if p.get('id') == other), other)
        _text(surface, f'Opinion of {other_name}: {relationship}/100', x + 12, y + 119,
              size='tiny', color=(189, 193, 193))

# ==================================================
# 16.5 — Modal showdown declarations and run end
# ==================================================
DEATH_NEW_RUN_RECT = pygame.Rect(546, 421, 274, 45)
DECLARATION_PANEL = pygame.Rect(367, 158, 632, 432)
DECLARATION_BUTTONS = tuple(
    pygame.Rect(390 + (i % 3) * 200, 289 + (i // 3) * 81, 184, 60)
    for i in range(9)
)


def get_declaration_at(pos):
    if pos is None:
        return None
    return next((i for i, rect in enumerate(DECLARATION_BUTTONS)
                 if rect.collidepoint(pos)), None)


def draw_declaration_panel(surface, mouse):
    from solitaireplus.games.poker.wild_west_165_rules import HAND_RANKS
    veil = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    veil.fill((9, 11, 13, 210))
    surface.blit(veil, (0, 0))
    draw_translucent_panel(surface, DECLARATION_PANEL, (20, 23, 25, 250),
                           border_color=(213, 162, 89), border_width=3, radius=14)
    title = get_holdem_fonts()['title'].render('DECLARE YOUR HAND', True, (249, 214, 145))
    surface.blit(title, title.get_rect(center=(DECLARATION_PANEL.centerx, 207)))
    _text(surface, 'Choose before the cards are scored. Wrong claims provoke the table.',
          DECLARATION_PANEL.x + 26, 251, color=(231, 217, 197))
    for idx, (rank, rect) in enumerate(zip(HAND_RANKS, DECLARATION_BUTTONS)):
        draw_modern_button(surface, rect, rank, mouse, get_holdem_fonts()['small'],
                           enabled=True, accent_color=(128, 94, 43))
        _text(surface, str(idx + 1), rect.x + 8, rect.y + 6,
              color=(203, 199, 184), size='tiny')
    _text(surface, 'Choose with the mouse or press 1–9. Poker rules still decide the winner.',
          DECLARATION_PANEL.x + 25, DECLARATION_PANEL.bottom - 33,
          color=(205, 200, 188), size='tiny')


def draw_death_overlay(surface, mouse, *, dead):
    # Draw after normal table but below the duel cutscene: no leaked bets.
    panel = pygame.Rect(399, 231, 570, 260)
    veil = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    veil.fill((5, 5, 6, 182))
    surface.blit(veil, (0, 0))
    draw_translucent_panel(surface, panel, (20, 20, 21, 252),
                           border_color=(176, 87, 68) if dead else (211, 172, 88),
                           border_width=3, radius=15)
    label = 'YOUR STORY ENDS HERE' if dead else 'LAST OUTLAW STANDING'
    title = get_holdem_fonts()['title'].render(label, True,
                        (244, 146, 125) if dead else (242, 213, 152))
    surface.blit(title, title.get_rect(center=(panel.centerx, panel.y + 62)))
    detail = ('Your Wild West run is over. Ordinary career progress is untouched.'
              if dead else 'You survived the saloon. Ride again whenever you choose.')
    for i, line in enumerate(_wrap(detail, get_holdem_fonts()['small'], panel.width - 55, 2)):
        txt = get_holdem_fonts()['small'].render(line, True, (231, 218, 195))
        surface.blit(txt, txt.get_rect(center=(panel.centerx, panel.y + 123 + i * 25)))
    draw_modern_button(surface, DEATH_NEW_RUN_RECT, 'NEW RUN', mouse,
                       get_holdem_fonts()['small'], enabled=True,
                       accent_color=(154, 102, 57))


# 16.6 — Unprovoked multi-outlaw draw confirmation

def draw_draw_warning(surface, mouse, target_name, armed_names, rounds=6):
    veil = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    veil.fill((8, 8, 11, 216))
    surface.blit(veil, (0, 0))
    draw_translucent_panel(surface, DRAW_PANEL, (32, 25, 23, 250),
                           border_color=(219, 143, 76), border_width=3, radius=13)
    title = get_holdem_fonts()['title'].render('UNPROVOKED DRAW', True, (255, 171, 111))
    surface.blit(title, title.get_rect(center=(DRAW_PANEL.centerx, DRAW_PANEL.y+47)))
    msg = (f'{target_name} has not reached maximum personal tension with you. '
           f'{len(armed_names)} outlaws will draw in response. You have {rounds} rounds. One miss is fatal.')
    lines = _wrap(msg, get_holdem_fonts()['small'], DRAW_PANEL.width - 56, max_lines=3)
    for i,line in enumerate(lines):
        _text(surface, line, DRAW_PANEL.x+28, DRAW_PANEL.y+100+i*25,
              color=(238, 217, 193))
    names = ', '.join(armed_names)
    for i,line in enumerate(_wrap('ARMED: ' + names, get_holdem_fonts()['small'],
                                 DRAW_PANEL.width-56, max_lines=2)):
        _text(surface, line, DRAW_PANEL.x+28, DRAW_PANEL.y+205+i*23,
              color=(247, 179, 127))
    draw_modern_button(surface, DRAW_CONFIRM_RECT, 'DRAW ANYWAY', mouse,
                       get_holdem_fonts()['small'], enabled=True,
                       accent_color=(169, 61, 44))
    draw_modern_button(surface, DRAW_CANCEL_RECT, 'HOLSTER', mouse,
                       get_holdem_fonts()['small'], enabled=True,
                       accent_color=(73, 119, 94))
