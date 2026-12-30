"""Wild West Hold'em: production tabletop, isolated poker engine and saloon UI.

This is a real app screen, entered from the Free Play menu. It intentionally
never imports or calls holdem_screen's career start/cash-out/reward functions.
Production Hold'em remains a separate instance with unchanged entry points.
"""
from __future__ import annotations
from dataclasses import dataclass, field
import random
import pygame

from solitaireplus.app import state, state_names
from solitaireplus.app.lazy import lazy
from solitaireplus.games.poker.wild_west_engine import create_wild_west_table
from solitaireplus.games.poker.wild_west_actions import resolve_player_action, player_mistake_warning
from solitaireplus.games.poker.wild_west_reactions import record_player_etiquette
from solitaireplus.games.poker.wild_west_social import SaloonSocial
from solitaireplus.games.poker.wild_west_165_rules import (
    HAND_RANKS, declare_hand, register_fold, should_npc_draw, eliminate_gunned_npc,
)
from solitaireplus.games.poker.wild_west_166_shootout import Shootout
from solitaireplus.games.poker.wild_west_166_rules import (
    GunfightReputation, armed_responder_indices, AMMO_CAPACITY,
)
from solitaireplus.games.poker.wild_west_dialogue import dialogue_message
from solitaireplus.games.poker.holdem_ui_state import holdem_chat_history
from solitaireplus.app import paths
from solitaireplus.games.poker.wild_west_saloon import speak, can_speak, ACTION_BY_KEY
from solitaireplus.games.poker.wild_west_presentation import (
    FOLD_RECT, CHECK_RECT, CALL_RECT, RAISE_RECT, SALOON_TALK_RECT,
    CHAT_PANEL, CHAT_CLOSE, HUD_RECT, get_action_at, get_chat_at,
    draw_status, draw_betting_row, draw_saloon_talk_button,
    draw_dialogue_menu, draw_hover_distrust, draw_wild_west_chat_text,
    draw_declaration_panel, get_declaration_at, draw_death_overlay,
    DEATH_NEW_RUN_RECT, DRAW_CONFIRM_RECT, DRAW_CANCEL_RECT,
    draw_draw_warning,
)
from solitaireplus.games.poker.card_art import poker_card_fronts, poker_card_back
from solitaireplus.games.poker.holdem_ui import (
    draw_texas_holdem, get_texas_holdem_action, get_holdem_bet_amount,
    reset_texas_holdem_ui_session, get_holdem_npc_delay, get_holdem_street_delay,
    get_holdem_next_hand_delay, is_holdem_auto_deal_enabled,
    handle_holdem_panel_click, handle_holdem_options_click,
    handle_holdem_manual_bet_click, handle_holdem_manual_bet_key,
    update_holdem_bet_slider, drag_holdem_bet_slider, stop_holdem_bet_slider_drag,
    clear_holdem_manual_bet, scroll_holdem_log, get_holdem_log_rows,
    holdem_log_history, add_holdem_chat_message, toggle_holdem_options,
)
from solitaireplus.games.poker.holdem_ui_state import (
    holdem_options_rect, holdem_exit_rect, holdem_next_hand_rect,
    HOLDEM_LOG_RECT, get_holdem_fonts,
)
from solitaireplus.games.poker.holdem_ui_options import is_holdem_options_open
from solitaireplus.games.poker.holdem_ui_widgets import draw_modern_button, draw_translucent_panel
from solitaireplus.games.poker.recap import handle_recap_action
from solitaireplus.games.poker.turn_flow import repair_betting_turn

window = lazy('solitaireplus.app.window')
table = lazy('solitaireplus.games.solitaire.table')
panels = lazy('solitaireplus.ui.panels')
fonts = lazy('solitaireplus.app.fonts')
buttons = lazy('solitaireplus.ui.buttons')
portraits = lazy('solitaireplus.npc.game_portraits')
sounds = lazy('solitaireplus.app.sounds')
free_play = lazy('solitaireplus.menus.free_play_select')

OPPONENTS = (
    {'id': 'ww_buck', 'name': 'Buck Hollister', 'age': 37, 'poker_aggression': 0.8, 'game_personality': 'aggressive'},
    {'id': 'ww_clara', 'name': 'Clara Hayes', 'age': 32, 'poker_aggression': 0.25, 'game_personality': 'timid'},
    {'id': 'ww_silas', 'name': 'Silas Boone', 'age': 44, 'poker_aggression': 0.9, 'game_personality': 'aggressive'},
    {'id': 'ww_elias', 'name': 'Elias Whitmore', 'age': 53, 'poker_aggression': 0.55, 'game_personality': 'opportunist'},
)
STARTING_STACK = 2500
SMALL_BLIND = 10


@dataclass
class SaloonRun:
    table: object
    social_world: SaloonSocial = field(default_factory=SaloonSocial)
    chat_open: bool = False
    target_index: int = 0
    dialog_hand: int = -1
    dialog_count: int = 0
    npc_at: int = 0
    street_at: int = 0
    next_hand_at: int = 0
    win_sound_at: int = 0
    settled_hand: int = 0
    status: str = 'Read the outlaws. Keep your blunders down.'
    status_until: int = 0
    chat_scroll: int = 0
    chat_signature: tuple | None = None
    chat_render_rows: list[str] = field(default_factory=list)
    fold_streak: int = 0
    fold_this_hand: bool = False
    declaration_pending: bool = False
    last_draw_hand: int = 0
    duel: Shootout | None = None
    pending_draw: int | None = None
    reputation: GunfightReputation = field(default_factory=GunfightReputation)
    dead: bool = False
    victory: bool = False
    duels_won: int = 0

    @property
    def game(self):
        return self.table.engine


run: SaloonRun | None = None


def _sound(name: str):
    # The app's audio manager owns volume, mute and cached sound assets.
    try:
        sounds.audio.play_sound(name)
    except (pygame.error, OSError, KeyError, AttributeError):
        pass


def _chips():
    _sound(random.choice(('poker_chips_1', 'poker_chips_2', 'poker_chips_3')))


def _announce(message: str, duration_ms: int = 4000):
    if run is not None:
        run.status = message
        run.status_until = pygame.time.get_ticks() + min(duration_ms, 5300)


def _log(speaker, message):
    add_holdem_chat_message(speaker, message)
    if run is not None:
        run.chat_scroll = 0


def _optional_west_sound(filename):
    """Asset hook: copy WAV into assets/wild_west/sfx/ when ready.

    Optional sounds never affect action logic or crash on absent mixer/assets.
    """
    path = paths.asset('wild_west', 'sfx', filename)
    if not path.is_file():
        return False
    try:
        if pygame.mixer.get_init():
            pygame.mixer.Sound(str(path)).play()
            return True
    except (pygame.error, OSError):
        pass
    return False



def _reset_ui():
    # The renderer has module-level sliders, histories and popups shared
    # with normal Hold'em; reset on both entry and exit.
    reset_texas_holdem_ui_session()
    state.holdem_active_tab = 'log'
    state.holdem_log_scroll = 0
    state.holdem_options_open = False
    state.holdem_quick_chat_open = False
    state.holdem_bet_fraction = 0.0


def start():
    """Start a fresh in-app Wild West run, using fixed chips (no career buy-in)."""
    global run
    # The player always gets their own private engine/session; opponents are
    # copied since PokerTableReads and AI can annotate NPC dictionaries.
    outlaw_records = [dict(npc) for npc in OPPONENTS]
    poker = create_wild_west_table(
        outlaw_records, starting_stack=STARTING_STACK, small_blind=SMALL_BLIND,
        npc_ids=[npc['id'] for npc in OPPONENTS],
    )
    game = poker.engine
    game.wild_west_mode = True
    # The native Quick Chat popup is replaced by the saloon dialogue system.
    game.quick_chat_enabled = False
    game.career_session_rated = False
    game.learning_store = None
    _reset_ui()
    run = SaloonRun(poker)
    run.reputation.initialize(poker)
    if not game.start_hand():
        run = None
        raise RuntimeError('Could not deal Wild West opening hand')
    _begin_hand()
    state.current_state = state_names.STATE_WILD_WEST_HOLDEM
    return True


def _begin_hand():
    if run is None:
        return
    run.npc_at = run.street_at = run.next_hand_at = 0
    run.dialog_hand = run.game.hand_number
    run.dialog_count = 0
    run.chat_open = False
    run.fold_this_hand = False
    run.declaration_pending = False
    run.pending_draw = None
    run.settled_hand = 0
    run.win_sound_at = 0
    state.holdem_bet_fraction = 0.0
    clear_holdem_manual_bet()
    event = run.social_world.on_new_hand(run.table)
    if event:
        speaker, utterance = event.split(': ', 1) if ': ' in event else ('Saloon', event)
        speaker = next((npc['name'] for npc in run.game.npcs
                        if npc.get('name', '').split()[0] == speaker), speaker)
        _log(speaker, utterance)
        _announce(event, 5000)
    _sound('card_draw')


def _report_settlement():
    if run is None or not run.game.hand_complete:
        return
    g = run.game
    if run.settled_hand == g.hand_number:
        return
    run.settled_hand = g.hand_number
    if not run.fold_this_hand:
        run.fold_streak = 0
    for idx, npc_id in enumerate(run.table.controller.npc_ids):
        if idx < len(g.npc_busted) and g.npc_busted[idx]:
            run.table.controller.social.participants[npc_id].alive = False
    if g.player_busted:
        run.table.controller.social.participants[run.table.controller.player_id].alive = False
    run.table.controller.social.finished = (
        len(run.table.controller.social.surviving_ids()) <= 1
    )
    _sound('card_flip')
    if 0 in g.winner_indexes:
        run.win_sound_at = pygame.time.get_ticks() + 450
    if g.player_busted:
        _announce('You have been eliminated. NEW RUN starts fresh.', 5300)
    elif g.all_npcs_busted():
        _announce('LAST OUTLAW STANDING! NEW RUN starts fresh.', 5300)
    else:
        _announce('Hand settled. Deal again when ready.', 3000)


def _next_hand():
    if run is None or (not run.game.hand_complete and not run.dead and not run.victory):
        return
    if run.dead or run.victory or run.game.player_busted or run.game.all_npcs_busted():
        start()
        return
    if run.game.start_hand():
        _begin_hand()


def _exit():
    global run
    # Return to Free Play without any normal Hold'em cash-out/reward entry.
    run = None
    _reset_ui()
    free_play.leave_free_play_game()
    state.current_state = state_names.STATE_FREE_PLAY_SELECT


def _selected_targets(target_index, aggressor):
    if run is None:
        return [], False
    return armed_responder_indices(run.table, run.social_world, run.reputation,
                                    target_index, aggressor)


def _request_draw(target_index):
    """Unprovoked attacks require an informed, explicit second click."""
    if run is None or not 0 <= target_index < len(run.game.npcs):
        return False
    if run.game.npc_busted[target_index]:
        return False
    if run.reputation.rounds <= 0:
        _announce('Your revolver is empty. Use Quick Chat to reload.')
        return False
    if run.last_draw_hand >= run.game.hand_number or not run.reputation.can_confront(run.game.hand_number):
        _announce(dialogue_message('confrontations', 'recovery',
                  'Your hands are still shaking. Let a full hand pass before another confrontation.'))
        return False
    targets, unprovoked = _selected_targets(target_index, 'player')
    if unprovoked:
        run.pending_draw = target_index
        run.chat_open = False
        _sound('button_click')
        return True
    return _begin_duel(target_index, 'player')


def _begin_duel(target_index: int, aggressor: str):
    if run is None or run.dead or run.victory or run.duel is not None:
        return False
    g = run.game
    if run.reputation.rounds <= 0 and aggressor == 'player':
        _announce('Your revolver is empty. Reload before drawing.')
        return False
    if run.last_draw_hand >= g.hand_number or not run.reputation.can_confront(g.hand_number):
        if aggressor == 'player':
            _announce(dialogue_message('confrontations', 'recovery',
                      'Your hands are still shaking. Let a full hand pass before another confrontation.'))
        return False
    indices, unprovoked = _selected_targets(target_index, aggressor)
    if not indices:
        return False
    social = run.table.controller.social
    player = social.participants[run.table.controller.player_id]
    try:
        run.reputation.start(g.hand_number, aggressor=aggressor, unprovoked=unprovoked)
    except ValueError:
        return False
    now = pygame.time.get_ticks()
    run.duel = Shootout(
        target_indices=indices, names={i: g.npcs[i].get('name', 'Outlaw') for i in indices},
        aggressor=aggressor, started_ms=now, player_level=1 + run.duels_won // 2,
        trust=player.trust, tension=social.tension,
        notoriety=run.reputation.notoriety, ammo=run.reputation.rounds,
        unprovoked=unprovoked,
    )
    run.last_draw_hand = g.hand_number
    run.chat_open = False
    run.pending_draw = None
    if unprovoked:
        social.adjust_tension(25)
        for idx in indices:
            social.participants[run.table.controller.npc_ids[idx]].adjust_distrust(
                run.table.controller.player_id, 20)
        _log('Saloon', dialogue_message('notifications','table_warn',
             'The remaining outlaws are on their feet, revolvers drawn.'))
    else:
        name = g.npcs[target_index].get('name', 'Outlaw')
        if aggressor == 'npc':
            _log('Saloon', dialogue_message('confrontations', 'npc_draw',
                 '{name} draws on you!', name=name))
        else:
            _log('Saloon', dialogue_message('confrontations', 'player_draw',
                 'You draw your revolver on {name}!', name=name))
    if not _optional_west_sound('revolver_draw.wav'):
        _sound('button_click')
    return True


def _fire_duel_timeout():
    if run is None or run.duel is None or run.duel.phase != 'aim':
        return
    run.duel.fail(pygame.time.get_ticks())
    _optional_west_sound('fatal_outcome.wav')


def _fire_duel():
    if run is None or run.duel is None or run.duel.phase != 'aim':
        return
    duel = run.duel
    shot = duel.fire(pygame.time.get_ticks())
    if shot.outcome == 'ignored':
        return
    run.reputation.rounds = duel.ammo
    if not _optional_west_sound('revolver_shot.wav'):
        _sound('button_click')
    if shot.outcome == 'hit':
        name = duel.names[shot.target_index]
        # Eliminate immediately on a successful shot. Keep committed chips in
        # the poker pot, even if additional armed outlaws remain.
        if not run.game.npc_busted[shot.target_index]:
            npc_id = eliminate_gunned_npc(run.table, shot.target_index)
            run.reputation.register_kill(run.table, npc_id, duel.aggressor)
            _log('Saloon', dialogue_message('confrontations', 'gunfight_hit',
                 '{name} falls to your shot.', name=name))
            _optional_west_sound('revolver_kill.wav')
        if duel.phase == 'result' and not duel.hit:
            _optional_west_sound('fatal_outcome.wav')
    else:
        _optional_west_sound('revolver_miss.wav')
        _optional_west_sound('fatal_outcome.wav')
    if duel.phase == 'result' and not duel.hit:
        _announce(dialogue_message('confrontations', 'gunfight_loss',
                   'An armed outlaw returned fire. Your run is over.'), 4500)


def _resolve_duel():
    if run is None or run.duel is None:
        return
    duel = run.duel
    if not duel.hit:
        run.dead = True
        run.table.controller.social.participants[run.table.controller.player_id].alive = False
        run.table.controller.social.finished = True
        _log('Saloon', dialogue_message('confrontations', 'gunfight_loss',
             'An armed outlaw returned fire. Your run is over.'))
        _announce(dialogue_message('notifications','run_over', 'Your run ends here.'), 5000)
    else:
        run.duels_won += 1
        run.reputation.confrontations_won += 1
        run.table.controller.social.adjust_tension(8)
        _log('Saloon', dialogue_message('confrontations', 'gunfight_win',
             'You survived. The remaining outlaws watch you carefully.'))
        _announce('Gunfight survived. Your notoriety has increased.', 3600)
        if run.game.all_npcs_busted():
            run.victory = True
            _announce(dialogue_message('notifications', 'last_outlaw',
                      'LAST OUTLAW STANDING!'), 5200)
    run.duel = None


def _refresh_outlaw_ai():
    if run is None:
        return
    social = run.table.controller.social
    for i, npc_id in enumerate(run.table.controller.npc_ids):
        if run.game.npc_busted[i]:
            continue
        npc = run.game.npcs[i]
        distrust = social.participants[npc_id].distrust.get(run.table.controller.player_id, 50)
        base = next((row['game_personality'] for row in OPPONENTS
                     if row['id'] == npc_id), 'balanced')
        if (distrust >= 82 or (run.reputation.notoriety >= 60 and distrust >= 66)) and social.tension >= 58:
            npc['game_personality'] = 'aggressive' if base != 'timid' else 'opportunist'
        elif distrust >= 67 and social.tension >= 40:
            npc['game_personality'] = 'escalator' if base != 'timid' else base
        else:
            npc['game_personality'] = base


def _act(command):
    if run is None:
        return False
    game = run.game
    if run.dead or run.victory or run.duel or run.declaration_pending or run.pending_draw is not None:
        return False
    if not game.can_player_act_now():
        _announce('Wait for your turn.')
        return False
    if command in ('bet', 'raise'):
        # When the rightmost production button says ALL IN for a player who
        # can only cover a call, it must use player_call, not player_raise.
        due = game.get_player_amount_to_call()
        if due > 0 and due >= game.player_stack:
            command = 'call'
        # Bad raises and bets reach the rules layer to register blunders.
    wager = get_holdem_bet_amount(game) if command in ('bet','raise') else 0
    accepted, msg = resolve_player_action(run.table, command, wager)
    reactions = record_player_etiquette(run.table, command, accepted, msg)
    if not accepted and msg.startswith(('Illegal check!', 'Illegal call!', 'Illegal wager!')):
        run.reputation.after_blunder(run.table)
    if not accepted:
        _announce(msg)
        if msg.startswith(('Illegal check!', 'Illegal call!', 'Illegal wager!')):
            _sound('poker_check')
            _log('Saloon', msg)
            for comment in reactions:
                _log('Outlaws', comment)
            warning = player_mistake_warning(run.table)
            if warning:
                _log('Saloon', warning)
        return False
    if command == 'fold' and not run.fold_this_hand:
        run.fold_this_hand = True
        run.fold_streak += 1
        complaint = register_fold(run.table, run.fold_streak)
        if complaint:
            run.reputation.after_fold_pressure(run.table, run.fold_streak)
        if complaint:
            _log('Outlaws', complaint)
            _announce(complaint, 2900)
    if command == 'check':
        _sound('poker_check')
    elif command in ('call','bet','raise'):
        _chips()
    else:
        _sound('button_click')
    if command in ('bet','raise'):
        clear_holdem_manual_bet()
    state.holdem_bet_fraction = 0.0
    run.npc_at = 0  # Late update schedules exactly one NPC turn.
    if not (command == 'fold' and run.fold_streak >= 4):
        _announce(msg, 2200)
    return True


def _talk(action_id):
    if run is None:
        return
    game = run.game
    idx = run.target_index
    if action_id == 'draw_revolver':
        _request_draw(idx)
        return
    if action_id == 'reload':
        if not can_speak(game.hand_number, run.dialog_hand, run.dialog_count):
            _announce('You have used your 3 saloon moves for this hand.')
            return
        if run.reputation.reload():
            run.dialog_count += 1
            _optional_west_sound('revolver_reload.wav')
            _log('You', dialogue_message('confrontations','reload',
                 'You reload your revolver. Six rounds ready.'))
            _announce('Revolver reloaded: 6 rounds.')
            run.chat_open = False
        else:
            _announce(dialogue_message('confrontations','full_ammo',
                      'Your revolver is already fully loaded.'))
        return
    if not can_speak(game.hand_number, run.dialog_hand, run.dialog_count):
        _announce('You have used your 3 saloon moves for this hand.')
        return
    if idx >= len(game.npcs) or game.npc_busted[idx]:
        _announce('That outlaw is no longer at the table.')
        return
    try:
        result = speak(run.table, action_id, run.table.controller.npc_ids[idx])
    except ValueError as exc:
        _announce(str(exc))
        return
    run.dialog_hand = game.hand_number
    run.dialog_count += 1
    action = ACTION_BY_KEY.get(action_id)
    if action is not None:
        run.reputation.after_chat(run.table.controller.npc_ids[idx],
                                  action_id, action.category, result.distrust_delta)
    _log('You', result.player_line)
    _log(game.npcs[idx].get('name', 'Outlaw'), result.reply_line)
    _announce(result.status)
    _sound('button_click')
    run.chat_open = False
    state.holdem_active_tab = 'chat'
    state.holdem_chat_unread = False


def enter():
    # start() normally creates the run before the router enters this screen.
    if run is None:
        start()


def leave():
    global run
    run = None
    _reset_ui()


def handle_event(event):
    if run is None:
        return
    game = run.game
    mouse = state.game_mouse_pos
    if run.pending_draw is not None:
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_ESCAPE, pygame.K_n):
                run.pending_draw = None
            elif event.key in (pygame.K_RETURN, pygame.K_y):
                _begin_duel(run.pending_draw, 'player')
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if DRAW_CONFIRM_RECT.collidepoint(mouse):
                _begin_duel(run.pending_draw, 'player')
            elif DRAW_CANCEL_RECT.collidepoint(mouse):
                run.pending_draw = None
        return
    if run.duel is not None:
        if run.duel.phase == 'aim' and (
            (event.type == pygame.KEYDOWN and event.key in (pygame.K_SPACE, pygame.K_RETURN))
            or (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1)
        ):
            _fire_duel()
        return
    if run.declaration_pending:
        if event.type == pygame.KEYDOWN and event.key in tuple(getattr(pygame, f'K_{i}') for i in range(1,10)):
            choice = event.key - pygame.K_1
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            choice = get_declaration_at(mouse)
        else:
            return
        if choice is not None:
            correct, message = declare_hand(run.table, choice)
            _log('You', f'I declare {HAND_RANKS[choice]}.')
            _log('Saloon', message)
            _announce(message, 3900)
            if not correct:
                _sound('poker_check')
            run.declaration_pending = False
            run.street_at = 0
            run.game.advance_after_betting_round()
        return
    if run.dead or run.victory:
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                _exit()
            elif event.key in (pygame.K_n, pygame.K_RETURN):
                start()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if holdem_exit_rect.collidepoint(mouse):
                _exit()
            elif DEATH_NEW_RUN_RECT.collidepoint(mouse) or holdem_next_hand_rect.collidepoint(mouse):
                start()
        return
    if event.type == pygame.KEYDOWN:
        if state.holdem_manual_bet_active and handle_holdem_manual_bet_key(event, game):
            return
        if event.key == pygame.K_ESCAPE:
            if run.chat_open:
                run.chat_open = False
            elif game.recap_open:
                game.recap_open = False
            elif state.holdem_options_open:
                state.holdem_options_open = False
            else:
                _exit()
            return
        if state.holdem_options_open or game.recap_open:
            return
        if event.key in (pygame.K_n, pygame.K_SPACE) and game.hand_complete:
            _next_hand()
            return
        commands = {pygame.K_f:'fold', pygame.K_k:'check', pygame.K_c:'call',
                    pygame.K_b:'bet', pygame.K_r:'raise'}
        if event.key in commands and not run.chat_open:
            _act(commands[event.key])
            return
    if event.type == pygame.MOUSEMOTION:
        drag_holdem_bet_slider(mouse)
        return
    if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
        stop_holdem_bet_slider_drag()
        return
    if event.type == pygame.MOUSEWHEEL and mouse and HOLDEM_LOG_RECT.collidepoint(mouse):
        if state.holdem_active_tab == 'chat':
            run.chat_scroll = max(0, run.chat_scroll + event.y)
        else:
            scroll_holdem_log(event.y, len(get_holdem_log_rows(holdem_log_history)))
        return
    if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1 or mouse is None:
        return
    if game.recap_open:
        handle_recap_action(game, get_texas_holdem_action(mouse, game))
        return
    if state.holdem_options_open:
        if handle_holdem_options_click(mouse):
            _sound('button_click')
        return
    # Popup is modal: clicks through it never trigger wagers/other actions.
    if run.chat_open:
        if not CHAT_PANEL.collidepoint(mouse):
            run.chat_open = False
            return
        kind, value = get_chat_at(mouse, run.target_index)
        if kind == 'close':
            run.chat_open = False
        elif kind == 'target':
            if value < len(game.npcs) and not game.npc_busted[value]:
                run.target_index = value
                _sound('button_click')
        elif kind == 'action':
            _talk(value)
        elif kind == 'reload':
            _talk('reload')
        return
    if SALOON_TALK_RECT.collidepoint(mouse):
        run.chat_open = not run.chat_open
        state.holdem_quick_chat_open = False
        _sound('button_click')
        return
    if holdem_options_rect.collidepoint(mouse):
        toggle_holdem_options()
        _sound('button_click')
        return
    # Unlike ordinary career Hold'em, Wild West lets you leave at any time.
    if holdem_exit_rect.collidepoint(mouse):
        _sound('button_click')
        _exit()
        return
    if game.hand_complete:
        recap_action = get_texas_holdem_action(mouse, game)
        if handle_recap_action(game, recap_action):
            _sound('button_click')
        elif holdem_next_hand_rect.collidepoint(mouse):
            _sound('button_click')
            _next_hand()
        return
    if handle_holdem_manual_bet_click(mouse, game):
        _sound('button_click')
        return
    if handle_holdem_panel_click(mouse):
        _sound('button_click')
        return
    if update_holdem_bet_slider(mouse, game):
        _sound('button_click')
        return
    action = get_action_at(mouse)
    if action:
        if action == 'raise':
            action = 'raise' if game.current_bet else 'bet'
        _act(action)


def late_update():
    if run is None:
        return
    game = run.game
    now = pygame.time.get_ticks()
    if run.duel is not None:
        if run.duel.timed_out(now):
            _fire_duel_timeout()
        if run.duel is not None and run.duel.result_ready(now):
            _resolve_duel()
        return
    if run.dead or run.victory or run.declaration_pending or run.pending_draw is not None:
        return
    if run.win_sound_at and now >= run.win_sound_at:
        run.win_sound_at = 0
        _sound('poker_hand_win')
    _report_settlement()
    # NPCs can challenge the player when repeated blunders have pushed them
    # beyond their personal distrust threshold. One confrontation per hand.
    if (not game.hand_complete and game.hand_number > run.last_draw_hand
            and run.reputation.can_confront(game.hand_number)):
        for idx, npc_id in enumerate(run.table.controller.npc_ids):
            if not game.npc_busted[idx] and should_npc_draw(run.table, npc_id,
                                                             game.hand_number, run.last_draw_hand, run.reputation.notoriety):
                _begin_duel(idx, 'npc')
                return
    if game.hand_complete:
        run.npc_at = run.street_at = 0
        if (not game.player_busted and not game.all_npcs_busted() and
                is_holdem_auto_deal_enabled() and not game.recap_open
                and not run.chat_open):
            if not run.next_hand_at:
                run.next_hand_at = now + get_holdem_next_hand_delay()
            elif now >= run.next_hand_at:
                _next_hand()
        else:
            run.next_hand_at = 0
        return
    run.next_hand_at = 0
    repair_betting_turn(game)
    if game.is_betting_round_complete():
        run.npc_at = 0
        if not run.street_at:
            run.street_at = now + get_holdem_street_delay()
            game.current_actor = -1
        elif now >= run.street_at:
            run.street_at = 0
            before = game.current_stage
            if before == 'river' and not game.player_folded and 0 in game.get_active_player_indexes() and len(game.get_active_player_indexes()) > 1:
                run.declaration_pending = True
                _announce('Declare your hand to finish the showdown.', 2900)
                return
            if game.advance_after_betting_round() and game.current_stage != before:
                if game.current_stage in ('flop', 'turn', 'river'):
                    _sound('card_draw')
        return
    run.street_at = 0
    if game.current_actor > 0:
        if not run.npc_at:
            run.npc_at = now + get_holdem_npc_delay()
        elif now >= run.npc_at:
            run.npc_at = 0
            idx = game.current_actor - 1
            _refresh_outlaw_ai()
            if game.run_next_npc_action():
                text = (game.npc_action_texts[idx] if idx < len(game.npc_action_texts) else '').lower()
                if text.startswith('checked'):
                    _sound('poker_check')
                elif text.startswith(('called', 'bet', 'raised')):
                    _chips()
                # Record the existing engine's decision in its native game log.
                # In addition, some personalities speak on their own at hand start.
    else:
        run.npc_at = 0


def draw():
    if run is None:
        return
    g = run.game
    surface = window.game_surface
    mouse = state.mouse_pos
    seconds = None
    if g.hand_complete and run.next_hand_at > 0:
        seconds = max(0, (run.next_hand_at - pygame.time.get_ticks() + 999) // 1000)
    draw_texas_holdem(
        surface, mouse, g,
        poker_card_fronts(table.game), poker_card_back(table.game),
        panels.draw_submenu_background, panels.draw_submenu_title,
        buttons.draw_menu_button, portraits.draw_npc_portrait,
        fonts.options_title_font, fonts.option_label_font,
        fonts.difficulty_detail_font, state.player_name,
        table.game.felt_surface, next_hand_seconds=seconds,
    )
    # The production Chat tab shrinks long utterances; replace its text-only
    # region with a native-size, word-wrapped Wild West chat history.
    if state.holdem_active_tab == 'chat':
        draw_wild_west_chat_text(surface, holdem_chat_history, run.chat_scroll, run)
    # Cover the disabled standard EXIT button with a real free-exit control.
    draw_modern_button(surface, holdem_exit_rect, 'EXIT', mouse,
                       get_holdem_fonts()['small'], enabled=True)
    if not g.recap_open and not is_holdem_options_open():
        active_status = run.status if pygame.time.get_ticks() < run.status_until else ''
        draw_status(surface, run.table, active_status, mouse, reputation=run.reputation)
        if not g.hand_complete and not run.dead and not run.victory:
            draw_betting_row(surface, g, mouse)
        elif run.dead or run.victory or g.player_busted or g.all_npcs_busted():
            draw_modern_button(surface, holdem_next_hand_rect, 'NEW RUN', mouse,
                               get_holdem_fonts()['small'], enabled=True,
                               accent_color=(155, 100, 46))
        if not (run.dead or run.victory):
            draw_saloon_talk_button(surface, mouse, run.chat_open, enabled=True)
        if not run.chat_open:
            draw_hover_distrust(surface, run.table, run.social_world, mouse,
                                reputation=run.reputation)
        if run.chat_open:
            draw_dialogue_menu(surface, run.table, mouse, run.target_index,
                               can_speak(g.hand_number, run.dialog_hand, run.dialog_count))
    if run.pending_draw is not None:
        target_index = run.pending_draw
        targets, _ = _selected_targets(target_index, 'player')
        draw_draw_warning(surface, mouse,
            run.game.npcs[target_index].get('name', 'Outlaw'),
            [run.game.npcs[i].get('name', 'Outlaw') for i in targets],
            rounds=run.reputation.rounds)
    if run.declaration_pending:
        draw_declaration_panel(surface, mouse)
    if run.dead or run.victory:
        draw_death_overlay(surface, mouse, dead=run.dead)
    if run.duel is not None:
        run.duel.draw(surface, pygame.time.get_ticks(), get_holdem_fonts()['title'])
