"""Blind Man's Bluff screen and sessions (moved out of legacy.py)."""
from solitaireplus.career import correspondence
from solitaireplus.games.poker.card_art import poker_card_fronts, poker_card_back
from solitaireplus.games.poker.blind_mans_bluff_ui import ACTION_BET as BLUFF_ACTION_BET
from solitaireplus.games.poker.blind_mans_bluff_ui import ACTION_CALL as BLUFF_ACTION_CALL
from solitaireplus.games.poker.blind_mans_bluff_ui import ACTION_CHECK as BLUFF_ACTION_CHECK
from solitaireplus.games.poker.blind_mans_bluff_ui import ACTION_FOLD as BLUFF_ACTION_FOLD
from solitaireplus.games.poker.blind_mans_bluff_ui import ACTION_NEXT_HAND as BLUFF_ACTION_NEXT_HAND
from solitaireplus.games.poker.blind_mans_bluff_ui import ACTION_RAISE as BLUFF_ACTION_RAISE
from solitaireplus.games.poker.blind_mans_bluff_ui import ACTION_RETURN as BLUFF_ACTION_RETURN
from solitaireplus.games.poker.blind_mans_bluff import BlindMansBluffGame
from solitaireplus.career import career_rewards
from solitaireplus.games.poker.blind_mans_bluff_ui import draw_blind_mans_bluff
from solitaireplus.games.poker.blind_mans_bluff_ui import get_blind_mans_bluff_action
from solitaireplus.games.poker.blind_mans_bluff_ui import get_blind_mans_bluff_bet_amount
from solitaireplus.games.poker.variant_quick_chat import reset_variant_quick_chat, controller_for
from solitaireplus.npc.manager import get_random_npc_group
import pygame
from solitaireplus.app import state
from solitaireplus.app import state_names
from solitaireplus.career.session_summary import track_night_cash
from solitaireplus.games.poker.bluff_presentation import update_bluff_presentation
from solitaireplus.app.lazy import lazy
table_stakes = lazy("solitaireplus.games.poker.table_stakes")
holdem_screen = lazy("solitaireplus.games.poker.holdem_screen")
holdem_ui = lazy("solitaireplus.games.poker.holdem_ui")
training = lazy("solitaireplus.career.training")
free_play_select = lazy("solitaireplus.menus.free_play_select")
game_globals = lazy("solitaireplus.app.game_globals")
table = lazy("solitaireplus.games.solitaire.table")
window = lazy("solitaireplus.app.window")
sounds = lazy("solitaireplus.app.sounds")
panels = lazy("solitaireplus.ui.panels")
night = lazy("solitaireplus.career.events.night")
leveling = lazy("solitaireplus.profile.leveling")
fonts = lazy("solitaireplus.app.fonts")


blind_mans_bluff_game = BlindMansBluffGame()


from types import SimpleNamespace as _RuntimeNamespace

_runtime_state = _RuntimeNamespace()
_runtime_state._setup = None
_runtime_state._setup_count = 3
_SETUP_CHOICES = [pygame.Rect(383 + i * 124, 315, 112, 58) for i in range(5)]
_SETUP_START = pygame.Rect(700, 430, 260, 52)
_SETUP_CANCEL = pygame.Rect(406, 430, 260, 52)


def open_bluff_setup():
    stack = min(state.career_cash, table_stakes.get_niche_poker_starting_stack(table_stakes.BLIND_MANS_BLUFF_MIN_BUY_IN))
    if stack < table_stakes.BLIND_MANS_BLUFF_MIN_BUY_IN:
        return False
    _runtime_state._setup = {"stack": stack, "error": ""}
    _runtime_state._setup_count = 3
    state.current_state = state_names.STATE_BLIND_MANS_BLUFF
    return True


def _cancel_setup():
    _runtime_state._setup = None
    if state.current_game_mode == "free":
        free_play_select.finish_free_play_sandbox()
        state.current_state = state_names.STATE_FREE_PLAY_SELECT
    else:
        state.current_state = state_names.STATE_CAREER_EVENT_SELECT


def _draw_setup():
    from solitaireplus.games.poker.blind_mans_bluff_ui import _draw_button
    panels.draw_submenu_background(overlay_alpha=150)
    surface = window.game_surface
    panel = pygame.Rect(333, 170, 700, 360)
    pygame.draw.rect(surface, (19, 42, 34), panel, border_radius=18)
    pygame.draw.rect(surface, (226, 187, 78), panel, 2, border_radius=18)
    def line(text, font, y):
        image = font.render(text, True, (245, 245, 240))
        surface.blit(image, image.get_rect(center=(683, y)))
    line("BLIND MAN'S BLUFF", fonts.options_title_font, 220)
    line("Choose AI opponents", fonts.option_label_font, 275)
    for i, rect in enumerate(_SETUP_CHOICES, 1):
        _draw_button(surface, rect, str(i), state.game_mouse_pos, fonts.option_label_font, accent=i == _runtime_state._setup_count)
    line(f"Buy-in: ${_runtime_state._setup['stack']:,} per seat", fonts.difficulty_detail_font, 400)
    _draw_button(surface, _SETUP_CANCEL, "BACK", state.game_mouse_pos, fonts.option_label_font)
    _draw_button(surface, _SETUP_START, "START TABLE", state.game_mouse_pos, fonts.option_label_font, accent=True)
    if _runtime_state._setup['error']:
        line(_runtime_state._setup['error'], fonts.difficulty_detail_font, 505)


def start_blind_mans_bluff_session(starting_stack=None, opponent_count=3):

    if starting_stack is None:
        starting_stack = table_stakes.get_niche_poker_starting_stack(
            table_stakes.BLIND_MANS_BLUFF_MIN_BUY_IN
        )

    starting_stack = min(max(0, int(starting_stack)), state.career_cash)
    if starting_stack < table_stakes.BLIND_MANS_BLUFF_MIN_BUY_IN:
        return False

    opponent_count = max(1, min(5, int(opponent_count)))
    opponents = get_random_npc_group(opponent_count)
    if len(opponents) < opponent_count:
        return False

    correspondence.observe_cash(state)
    state.career_cash -= starting_stack
    correspondence.observe_cash(state, "Blind Man's Bluff")
    state.blind_mans_bluff_starting_stack = starting_stack
    state.blind_mans_bluff_session_net = 0
    state.blind_mans_bluff_buy_in_active = True
    blind_mans_bluff_game.session_xp_rewarded = False

    blind_mans_bluff_game.learning_store = game_globals.game_namespace().get("career_poker_learning") if state.current_game_mode == "career" else None
    # The last session's Quick Chat menu, queued replies and history do not carry over.
    reset_variant_quick_chat("blind_mans_bluff")
    from solitaireplus.games.poker.npc_inputs import career_poker_opponent
    opponents = [career_poker_opponent(state, npc) for npc in opponents]
    if not blind_mans_bluff_game.start_session(opponents, starting_stack):
        correspondence.observe_cash(state)
        state.career_cash += starting_stack
        correspondence.observe_cash(state, "Blind Man's Bluff")
        state.blind_mans_bluff_buy_in_active = False
        return False

    state.career_event_has_activity = True
    state.current_state = state_names.STATE_BLIND_MANS_BLUFF
    sounds.audio.play_sound("card_shuffle")
    return True


def finish_blind_mans_bluff_session():

    if state.blind_mans_bluff_buy_in_active:
        correspondence.observe_cash(state)
        state.career_cash += blind_mans_bluff_game.player_stack
        correspondence.observe_cash(state, "Blind Man's Bluff")
        state.blind_mans_bluff_session_net = (
            blind_mans_bluff_game.player_stack
            - state.blind_mans_bluff_starting_stack
        )
        state.blind_mans_bluff_buy_in_active = False

    if blind_mans_bluff_game.hands_played > 0:
        state.career_event_has_activity = True

    won_bluff_session = (
        state.blind_mans_bluff_session_net > 0
        or blind_mans_bluff_game.hands_won > blind_mans_bluff_game.hands_lost
    )

    if (
            blind_mans_bluff_game.hands_played > 0
            and not getattr(blind_mans_bluff_game, "session_xp_rewarded", False)
    ):
        leveling.award_game_xp("blind_mans_bluff", won=won_bluff_session)
        blind_mans_bluff_game.session_xp_rewarded = True

    if (
            state.current_game_mode == "career"
            and blind_mans_bluff_game.hands_played > 0
            and not blind_mans_bluff_game.reward_claimed
    ):
        if state.blind_mans_bluff_session_net > 0:
            reward_key = "profit"
        elif state.blind_mans_bluff_session_net == 0:
            reward_key = "break_even"
        else:
            reward_key = "loss"

        rating_gain = training.TRAINING_RATING_REWARDS["blind_mans_bluff"][reward_key]
    
        won_session = won_bluff_session
        if won_session:
            career_rewards.award_fans_for_rating_win(
                rating_gain,
                "Blind Man's Bluff session"
            )

        night.record_career_event_result(
            "blind_mans_bluff",
            won=won_session,
            net=state.blind_mans_bluff_session_net,
            hands=blind_mans_bluff_game.hands_played,
            hands_won=blind_mans_bluff_game.hands_won,
        )
        track_night_cash(game_globals.game_namespace(), "blind_mans_bluff", state.blind_mans_bluff_session_net)
        blind_mans_bluff_game.reward_claimed = True

    if state.current_game_mode == "free":
        free_play_select.finish_free_play_sandbox()
        state.current_state = state_names.STATE_FREE_PLAY_SELECT
    else:
        state.current_state = state_names.STATE_CAREER_EVENT_SELECT


def handle_event(event):
    """Old main-loop event branch for STATE_BLIND_MANS_BLUFF."""
    if _runtime_state._setup is not None:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            _cancel_setup()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and state.game_mouse_pos is not None:
            pos = state.game_mouse_pos
            for i, rect in enumerate(_SETUP_CHOICES, 1):
                if rect.collidepoint(pos):
                    sounds.audio.play_sound("button_click")
                    _runtime_state._setup_count = i
            if _SETUP_CANCEL.collidepoint(pos):
                sounds.audio.play_sound("button_click")
                _cancel_setup()
            elif _SETUP_START.collidepoint(pos):
                sounds.audio.play_sound("button_click")
                if start_blind_mans_bluff_session(_runtime_state._setup['stack'], _runtime_state._setup_count):
                    _runtime_state._setup = None
                else:
                    _runtime_state._setup['error'] = "Not enough cash or available opponents."
        return

    if event.type == pygame.MOUSEWHEEL:
        if controller_for("blind_mans_bluff").handle_history_wheel(state.game_mouse_pos, event.y):
            return

    if (
            event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and state.game_mouse_pos is not None
    ):
        bluff_action = get_blind_mans_bluff_action(
            state.game_mouse_pos,
            blind_mans_bluff_game
        )

        if bluff_action == BLUFF_ACTION_RETURN:
            sounds.audio.play_sound("button_click")
            finish_blind_mans_bluff_session()

        elif bluff_action == BLUFF_ACTION_NEXT_HAND:
            if blind_mans_bluff_game.start_hand():
                sounds.audio.play_sound("card_shuffle")

        elif bluff_action == BLUFF_ACTION_CHECK:
            if blind_mans_bluff_game.player_check():
                sounds.audio.play_sound("poker_check")

        elif bluff_action == BLUFF_ACTION_BET:
            bluff_bet_amount = get_blind_mans_bluff_bet_amount(
                blind_mans_bluff_game
            )
            if blind_mans_bluff_game.player_bet(bluff_bet_amount):
                holdem_screen.play_texas_holdem_chip_sound()

        elif bluff_action == BLUFF_ACTION_RAISE:
            amount = get_blind_mans_bluff_bet_amount(blind_mans_bluff_game)
            if blind_mans_bluff_game.player_raise(amount):
                holdem_screen.play_texas_holdem_chip_sound()

        elif bluff_action == BLUFF_ACTION_CALL:
            if blind_mans_bluff_game.player_call():
                holdem_screen.play_texas_holdem_chip_sound()

        elif bluff_action == BLUFF_ACTION_FOLD:
            if blind_mans_bluff_game.player_fold():
                sounds.audio.play_sound("button_click")


def sync_npc_delay(game):
    """Pace the NPC turns by the table speed (as at the Hold'em tables)."""
    game.npc_delay_seconds = holdem_ui.get_holdem_npc_delay() / 1000


def draw():
    """Old draw-chain branch for STATE_BLIND_MANS_BLUFF."""

    if _runtime_state._setup is not None:
        _draw_setup()
        return

    # A due NPC turn runs before the presentation, so its chips and sounds show this frame.
    sync_npc_delay(blind_mans_bluff_game)
    blind_mans_bluff_game.update()
    update_bluff_presentation(blind_mans_bluff_game, sounds.audio.play_sound)
    draw_blind_mans_bluff(
        window.game_surface,
        state.game_mouse_pos,
        blind_mans_bluff_game,
        state.player_name,
        panels.draw_submenu_background,
        fonts.options_title_font,
        fonts.option_label_font,
        fonts.difficulty_detail_font,
        card_fronts=poker_card_fronts(table.game),
        card_back_surface=poker_card_back(table.game),
    )
