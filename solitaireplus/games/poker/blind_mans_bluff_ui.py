from solitaireplus.npc.game_portraits import get_npc_portrait_surface
from solitaireplus.npc.portrait_ui import get_npc_initials
from solitaireplus.games.poker.bluff_presentation import draw_bluff_effects
from types import SimpleNamespace
from solitaireplus.games.poker.bluff_layout import opponent_centers

import pygame

from solitaireplus.games.poker.niche_common import RANK_VALUES
from solitaireplus.games.poker.core import format_poker_display_name
from solitaireplus.games.poker.speech import is_poker_chat_popups_enabled


ACTION_RETURN = "return"
ACTION_NEXT_HAND = "next_hand"
ACTION_CHECK = "check"
ACTION_BET = "bet"
ACTION_RAISE = "raise"
ACTION_CALL = "call"
ACTION_FOLD = "fold"

BET_PRESET_RECTS = {
    "MIN": pygame.Rect(785, 640, 100, 34),
    "1/2 POT": pygame.Rect(895, 640, 100, 34),
    "POT": pygame.Rect(1005, 640, 100, 34),
    "MAX": pygame.Rect(1115, 640, 100, 34),
}
# Module-private table UI state, kept on one holder so no 'global' statement is needed.
_ui = SimpleNamespace(selected_bet_label="POT")

WHITE = (245, 245, 240)
CREAM = (236, 221, 181)
GOLD = (226, 187, 78)
RED = (190, 70, 70)
DARK = (18, 23, 24)

CARD_SIZE = (84, 118)
BLUFF_RETURN_RECT = pygame.Rect(1120, 25, 205, 44)
BLUFF_NEXT_RECT = pygame.Rect(895, 690, 205, 44)
BLUFF_ACTION_RECTS = {
    ACTION_FOLD: pygame.Rect(800, 690, 135, 44),
    ACTION_CHECK: pygame.Rect(945, 690, 150, 44),
    ACTION_CALL: pygame.Rect(945, 690, 150, 44),
    ACTION_BET: pygame.Rect(1105, 690, 180, 44),
    ACTION_RAISE: pygame.Rect(1105, 690, 180, 44),
}



_scaled_card_cache = {}


def _card_key(card):
    if not card:
        return None
    suit_letter = {
        "Clubs": "C",
        "Diamonds": "D",
        "Hearts": "H",
        "Spades": "S",
    }.get(card.get("suit"))
    if not suit_letter:
        return None
    return f"{card.get('rank')}{suit_letter}"


def _load_card(card, card_fronts, size=CARD_SIZE):
    key = _card_key(card)
    if key is None or not isinstance(card_fronts, dict):
        return None
    source = card_fronts.get(key)
    if source is None:
        return None
    cache_key = (key, tuple(size), id(source))
    if cache_key not in _scaled_card_cache:
        _scaled_card_cache[cache_key] = pygame.transform.smoothscale(source, size)
    return _scaled_card_cache[cache_key]


def _load_portrait(npc, size=(82, 82)):
    if not isinstance(npc, dict):
        return None
    return get_npc_portrait_surface(npc, size[0])


def _draw_card(surface, card, rect, font, card_fronts, card_back_surface, face_up=True):
    image = _load_card(card, card_fronts, rect.size) if face_up else card_back_surface
    if image is not None and image.get_size() != rect.size:
        image = pygame.transform.smoothscale(image, rect.size)
    if image is not None:
        surface.blit(image, rect)
        return
    pygame.draw.rect(surface, WHITE if face_up else (48, 73, 145), rect, border_radius=5)
    pygame.draw.rect(surface, DARK, rect, 2, border_radius=5)
    if face_up and card:
        text = font.render(f"{card['rank']} {card['suit'][0]}", True, DARK)
        surface.blit(text, text.get_rect(center=rect.center))


def _draw_button(surface, rect, text, mouse_pos, font, enabled=True, accent=False):
    hovered = enabled and mouse_pos is not None and rect.collidepoint(mouse_pos)
    if enabled:
        fill = (45, 105, 73) if hovered else (29, 72, 54)
        border = GOLD if hovered or accent else (220, 225, 222)
        color = WHITE
    else:
        fill = (58, 62, 61)
        border = (118, 124, 121)
        color = (148, 152, 150)
    pygame.draw.rect(surface, fill, rect, border_radius=8)
    pygame.draw.rect(surface, border, rect, 3 if hovered else 2, border_radius=8)
    label = font.render(text, True, color)
    if label.get_width() > rect.width - 14:
        factor = (rect.width - 14) / label.get_width()
        label = pygame.transform.smoothscale(label, (rect.width - 14, max(1, round(label.get_height()*factor))))
    surface.blit(label, label.get_rect(center=rect.center))


# The widest line the 490 px status panel holds with a margin each side.
STATUS_TEXT_WIDTH = 466


def _wrap_rows(font, text, width):
    """Word-wrap text into rows no wider than width (a longer single word keeps its row)."""
    rows = [""]
    for word in str(text).split():
        trial = (rows[-1] + " " + word).strip()
        if rows[-1] and font.size(trial)[0] > width:
            rows.append(word)
        else:
            rows[-1] = trial
    return rows


def get_blind_mans_bluff_bet_amount(game):
    presets = game.get_player_bet_presets()
    if not presets:
        return 0

    by_label = {label: amount for label, amount in presets}
    if _ui.selected_bet_label in by_label:
        return by_label[_ui.selected_bet_label]

    # POT can collapse into another amount when stacks are short. Prefer the
    # largest non-all-in option, then fall back to the maximum legal bet.
    if len(presets) >= 2:
        return presets[-2][1]
    return presets[-1][1]


def get_blind_mans_bluff_action(mouse_pos, game):
    if mouse_pos is None:
        return None
    if game.hand_complete:
        if BLUFF_RETURN_RECT.collidepoint(mouse_pos):
            return ACTION_RETURN
        if game.can_start_next_hand() and BLUFF_NEXT_RECT.collidepoint(mouse_pos):
            return ACTION_NEXT_HAND

    actions = set(game.get_player_actions())

    if ACTION_BET in actions or ACTION_RAISE in actions:
        available_labels = {label for label, _ in game.get_player_bet_presets()}
        for label, rect in BET_PRESET_RECTS.items():
            if label in available_labels and rect.collidepoint(mouse_pos):
                _ui.selected_bet_label = label
                return None

    for action in (ACTION_FOLD, ACTION_CHECK, ACTION_CALL, ACTION_BET, ACTION_RAISE):
        if action in actions and BLUFF_ACTION_RECTS[action].collidepoint(mouse_pos):
            return action
    return None


def draw_blind_mans_bluff(
        surface,
        mouse_pos,
        game,
        player_name,
        draw_submenu_background,
        title_font,
        label_font,
        detail_font,
        card_fronts=None,
        card_back_surface=None,
):
    draw_submenu_background(overlay_alpha=112)

    title = title_font.render("BLIND MAN'S BLUFF", True, WHITE)
    surface.blit(title, title.get_rect(center=(683, 42)))

    # A table only, with no rectangular panel behind it. This keeps the screen
    # in the same darker-modern family as the poker tables without the old box.
    table = pygame.Rect(150, 95, 1066, 530)
    pygame.draw.ellipse(surface, (82, 54, 35), table, 14)
    inner = table.inflate(-26, -26)
    pygame.draw.ellipse(surface, (28, 103, 67), inner)
    pygame.draw.ellipse(surface, (225, 214, 178), inner, 2)

    opener_name = game.get_name(getattr(game, "opening_index", 0))
    opener_badge = pygame.Rect(150, 28, 256, 34)
    badge = pygame.Surface(opener_badge.size, pygame.SRCALPHA)
    pygame.draw.rect(badge, (12, 27, 23, 205), badge.get_rect(), border_radius=10)
    surface.blit(badge, opener_badge.topleft)
    pygame.draw.rect(surface, GOLD, opener_badge, 2, border_radius=10)
    opener_text = detail_font.render(f"Opening action: {opener_name}", True, CREAM)
    surface.blit(opener_text, opener_text.get_rect(center=opener_badge.center))

    for npc_index, (npc, (cx, cy)) in enumerate(zip(game.npcs, opponent_centers(len(game.npcs)))):
        table_index = npc_index + 1
        seat_panel = pygame.Rect(cx - 108, 106, 216, 238)
        pygame.draw.rect(surface, (19, 49, 39), seat_panel, border_radius=14)
        active = not game.hand_complete and getattr(game, "current_actor", None) == table_index
        pygame.draw.rect(surface, GOLD if active else (85, 124, 105), seat_panel, 2, border_radius=14)
        portrait_rect = pygame.Rect(cx + 38, cy - 40, 56, 56)
        portrait = _load_portrait(npc, portrait_rect.size)
        if portrait is not None:
            surface.blit(portrait, portrait_rect)
        else:
            pygame.draw.rect(surface, (60, 69, 68), portrait_rect, border_radius=12)
            initials = detail_font.render(get_npc_initials(npc), True, WHITE)
            surface.blit(initials, initials.get_rect(center=portrait_rect.center))
        pygame.draw.rect(surface, GOLD, portrait_rect, 2, border_radius=12)

        card_rect = pygame.Rect(cx - 42, cy - 72, 72, 100)
        card = game.cards[table_index] if table_index < len(game.cards) else None
        _draw_card(surface, card, card_rect, detail_font, card_fronts, card_back_surface, face_up=True)

        name = format_poker_display_name(npc.get("name", "Opponent"))
        name_surface = detail_font.render(name, True, WHITE)
        if name_surface.get_width() > 200:
            name_surface = pygame.transform.smoothscale(name_surface, (200, max(1, round(name_surface.get_height()*200/name_surface.get_width()))))
        surface.blit(name_surface, name_surface.get_rect(center=(cx, cy + 48)))
        stack = game.npc_stacks[npc_index] if npc_index < len(game.npc_stacks) else 0
        stack_surface = detail_font.render(f"${stack:,}", True, CREAM)
        surface.blit(stack_surface, stack_surface.get_rect(center=(cx, cy + 72)))

        if table_index < len(game.folded) and game.folded[table_index]:
            shade = pygame.Surface(card_rect.size, pygame.SRCALPHA)
            shade.fill((0, 0, 0, 135))
            surface.blit(shade, card_rect.topleft)
            fold = label_font.render("FOLDED", True, RED)
            surface.blit(fold, fold.get_rect(center=card_rect.center))

        if game.hand_complete and table_index in game.last_winner_indexes:
            pygame.draw.rect(surface, GOLD, card_rect.inflate(8, 8), 4, border_radius=7)

        chat = game.last_chat[table_index] if table_index < len(game.last_chat) else ""
        if chat and is_poker_chat_popups_enabled():
            text = detail_font.render(chat, True, GOLD)
            if text.get_width() > 200:
                scale = 200 / text.get_width()
                text = pygame.transform.smoothscale(text, (200, max(1, round(text.get_height()*scale))))
            surface.blit(text, text.get_rect(center=(cx, cy + 140)))

        if table_index < len(game.last_actions) and game.last_actions[table_index]:
            action = detail_font.render(game.last_actions[table_index], True, (225, 230, 227))
            surface.blit(action, action.get_rect(center=(cx, cy + 100)))

    player_card_rect = pygame.Rect(641, 465, *CARD_SIZE)
    player_card = game.cards[0] if game.cards else None
    reveal_player = game.hand_complete
    _draw_card(
        surface,
        player_card,
        player_card_rect,
        detail_font,
        card_fronts,
        card_back_surface,
        face_up=reveal_player,
    )
    if not reveal_player:
        hidden = detail_font.render("YOUR CARD IS FACING THE TABLE", True, GOLD)
        surface.blit(hidden, hidden.get_rect(center=(683, 599)))
    elif 0 in game.last_winner_indexes:
        pygame.draw.rect(surface, GOLD, player_card_rect.inflate(8, 8), 4, border_radius=7)

    player_label = label_font.render(str(player_name or "Player"), True, WHITE)
    surface.blit(player_label, player_label.get_rect(center=(683, 627)))

    status_rect = pygame.Rect(438, 355, 490, 105)
    status_panel = pygame.Surface(status_rect.size, pygame.SRCALPHA)
    pygame.draw.rect(status_panel, (13, 26, 23, 218), status_panel.get_rect(), border_radius=12)
    surface.blit(status_panel, status_rect.topleft)
    pygame.draw.rect(surface, (137, 158, 148), status_rect, 2, border_radius=12)

    draw_bluff_effects(surface, game)
    pot = label_font.render(f"Pot: ${game.pot:,}", True, GOLD)
    surface.blit(pot, pot.get_rect(center=(683, 374)))
    if game.current_bet and not game.hand_complete:
        stake_text = f"Bet ${game.current_bet:,}"
        # On the human's turn the minimum raise is shown only when it may raise. A stack
        # short of a full raise can only raise all-in: the line shows that amount, as the
        # raise button does.
        if game.bet_state != "player_response":
            stake_text += f"  •  Minimum raise to ${game.get_minimum_raise_to():,}"
        elif game.can_player_raise():
            all_in_to = game.player_stack + game.round_bets[0]
            if all_in_to < game.get_minimum_raise_to():
                stake_text += f"  •  All-in raise to ${all_in_to:,}"
            else:
                stake_text += f"  •  Minimum raise to ${game.get_minimum_raise_to():,}"
    elif game.bet_state == "player_open" and not game.hand_complete and game.get_max_open_bet() > 0:
        # The open range is the human's own: only on its turn to open.
        stake_text = f"Ante ${game.ante:,}  •  Open ${game.get_min_open_bet():,}-${game.get_max_open_bet():,}"
    else:
        stake_text = f"Ante ${game.ante:,}"
    stakes = detail_font.render(
        stake_text,
        True,
        CREAM,
    )
    surface.blit(stakes, stakes.get_rect(center=(683, 399)))

    visible_cards = [
        game.cards[index]
        for index in game.get_active_indexes()
        if index != 0 and game.cards[index] is not None
    ] if game.cards else []
    if visible_cards and not game.hand_complete:
        visible_high = max(visible_cards, key=lambda card: RANK_VALUES[card["rank"]])
        info_text = f"Highest card you can see: {visible_high['rank']}"
    else:
        info_text = game.result_text
    info_rows = [info_text]
    if game.hand_complete and detail_font.size(info_text)[0] > STATUS_TEXT_WIDTH:
        # A long result (a payout list, an uncalled refund) takes the free prompt row too.
        info_rows = _wrap_rows(detail_font, info_text, STATUS_TEXT_WIDTH)[:2]
    for row_index, row in enumerate(info_rows):
        info = detail_font.render(row, True, WHITE)
        surface.blit(info, info.get_rect(center=(683, 422 + 24 * row_index)))

    if getattr(game, "pending_npc_at", 0) and not game.hand_complete:
        # An NPC's thinking pause: say whose turn it is ("<name> is thinking…").
        response_text = game.result_text
    elif game.bet_state == "player_response" and not game.hand_complete:
        # Raising is named only when the raise button is offered (as at Five-O).
        response_text = (f"Call ${game.get_player_amount_to_call():,}, raise, or fold blind."
                         if game.can_player_raise() else
                         f"Call ${game.get_player_amount_to_call():,} or fold blind.")
    elif not game.hand_complete:
        response_text = "Everyone else can see your card. Read their betting."
    else:
        response_text = ""

    if response_text:
        response = detail_font.render(response_text, True, (235, 215, 155))
        surface.blit(response, response.get_rect(center=(683, 446)))

    actions = set(game.get_player_actions())
    if not game.hand_complete:
        if ACTION_FOLD in actions:
            _draw_button(surface, BLUFF_ACTION_RECTS[ACTION_FOLD], "FOLD", mouse_pos, label_font)
        if ACTION_CHECK in actions:
            _draw_button(surface, BLUFF_ACTION_RECTS[ACTION_CHECK], "CHECK", mouse_pos, label_font)
        if ACTION_CALL in actions:
            _draw_button(surface, BLUFF_ACTION_RECTS[ACTION_CALL], f"CALL ${game.get_player_amount_to_call():,}", mouse_pos, label_font)
        if ACTION_BET in actions or ACTION_RAISE in actions:
            presets = game.get_player_bet_presets()
            available = {label: amount for label, amount in presets}
            for label, rect in BET_PRESET_RECTS.items():
                if label not in available:
                    continue
                selected = (label == _ui.selected_bet_label)
                _draw_button(
                    surface,
                    rect,
                    f"{label} ${available[label]:,}",
                    mouse_pos,
                    detail_font,
                    accent=selected,
                )
            bet_amount = get_blind_mans_bluff_bet_amount(game)
            _draw_button(
                surface,
                BLUFF_ACTION_RECTS[ACTION_RAISE if ACTION_RAISE in actions else ACTION_BET],
                f"{'RAISE TO' if ACTION_RAISE in actions else 'BET'} ${bet_amount:,}",
                mouse_pos,
                label_font,
                accent=True,
            )

    if game.hand_complete:
        _draw_button(surface, BLUFF_NEXT_RECT, "NEXT HAND", mouse_pos, label_font, enabled=game.can_start_next_hand())
        _draw_button(surface, BLUFF_RETURN_RECT, "CASH OUT", mouse_pos, label_font, accent=True)
    else:
        _draw_button(surface, BLUFF_RETURN_RECT, "CASH OUT", mouse_pos, label_font, enabled=False)

    session = detail_font.render(
        f"Session: {game.get_session_net():+d}   Hands: {game.hands_played}",
        True,
        (216, 222, 219),
    )
    surface.blit(session, (24, 606))
    stack = label_font.render(f"Your stack: ${game.player_stack:,}", True, CREAM)
    surface.blit(stack, stack.get_rect(center=(683, 654)))


# === POKER CAREER POLISH BATCH: Blind Man's Bluff Quick Chat / status ===
from solitaireplus.games.poker.variant_quick_chat import controller_for as _variant_qc_controller_for
_bluff_variant_qc = _variant_qc_controller_for("blind_mans_bluff")
_bluff_draw_base = draw_blind_mans_bluff
_bluff_action_base = get_blind_mans_bluff_action
_BLUFF_CHAT_ANCHOR = pygame.Rect(956, 10, 156, 50)


def draw_blind_mans_bluff(*args, **kwargs):
    result = _bluff_draw_base(*args, **kwargs)
    surface = args[0] if len(args) > 0 else kwargs.get("surface")
    mouse_pos = args[1] if len(args) > 1 else kwargs.get("mouse_pos")
    game = args[2] if len(args) > 2 else kwargs.get("game")
    if surface is not None and game is not None:
        _bluff_variant_qc.draw_status_ribbon(surface, game, pygame.Rect(515, 68, 336, 34))
        _bluff_variant_qc.draw(
            surface, mouse_pos, game, _BLUFF_CHAT_ANCHOR, post_message=None, five_o=True,
            history_rect=pygame.Rect(24, 635, 520, 104),
        )
    return result


def get_blind_mans_bluff_action(mouse_pos, game):
    _bluff_variant_qc.bind(game)
    if _bluff_variant_qc.handle_click(mouse_pos, post_message=None):
        return "ui_click"
    return _bluff_action_base(mouse_pos, game)
