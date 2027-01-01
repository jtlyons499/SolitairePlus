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
from solitaireplus.games.poker.wild_west_dealing_engine import WildWestDealingGame
from solitaireplus.games.poker.wild_west_dealing import DealerSocial, DealerDispute
from solitaireplus.games.poker.wild_west_dealing_preferences import load_style
from solitaireplus.games.poker.wild_west_dealing_ui import DealerPanel, SETTINGS, INCIDENTS, button, draw_burn_pile
from solitaireplus.games.poker.wild_west_actions import resolve_player_action, crossed_blunder_thresholds
from solitaireplus.games.poker.wild_west_reactions import record_player_etiquette
from solitaireplus.games.poker.wild_west_social import SaloonSocial
from solitaireplus.games.poker.wild_west_progression import RunProgression
from solitaireplus.games.poker.wild_west_table_talk import TableTalk, available as table_available, label as table_label, short_name
from solitaireplus.games.poker.wild_west_dialogue_contract import SONG_IDS, TABLE_ACTIONS
from solitaireplus.games.poker.wild_west_journal import fresh_targets
from solitaireplus.games.poker.wild_west_feed import DialogueFeed, ScrollFeed, AmbientCadence
from solitaireplus.games.poker.wild_west_dynamics import SaloonDrama
from solitaireplus.games.poker.wild_west_dynamics_ui import draw_standoff, choice_at
from solitaireplus.games.poker.wild_west_roster_ui import ROSTER_BUTTON, draw_roster, roster_click
from solitaireplus.games.poker.wild_west_roster import RosterSelection
from solitaireplus.games.poker.wild_west_165_rules import (
    HAND_RANKS, declare_hand, register_fold, should_npc_draw, eliminate_gunned_npc,
)
from solitaireplus.games.poker.wild_west_166_shootout import Shootout
from solitaireplus.games.poker.wild_west_confrontations import ChallengeHistory
from solitaireplus.games.poker.wild_west_challenge_ui import draw_challenge, challenge_choice_at
from solitaireplus.games.poker.wild_west_166_rules import (
    GunfightReputation, armed_responder_indices, AMMO_CAPACITY,
)
from solitaireplus.games.poker.wild_west_dialogue import dialogue_message, reset_message_rotation, player_line
from solitaireplus.games.poker.wild_west_dialogue_contract import format_line
from solitaireplus.games.poker.wild_west_saloon import dialogue_fields
from solitaireplus.games.poker.holdem_ui_state import holdem_chat_history
from solitaireplus.app import paths
from solitaireplus.games.poker.wild_west_saloon import speak, can_speak, ACTION_BY_KEY, DIRECT_ADDITIONS, DISCUSS_ACTIONS, action_available
from solitaireplus.games.poker.wild_west_presentation import (
    FOLD_RECT, CHECK_RECT, CALL_RECT, RAISE_RECT,
    CHAT_PANEL, CHAT_CLOSE, HUD_RECT, get_action_at, get_chat_at,
    draw_status, draw_betting_row,
    draw_dialogue_menu, draw_hover_distrust, draw_wild_west_feed, scroll_wild_west_feed,
    WW_FEED_RECT, get_feed_tab_at,
    draw_declaration_panel, get_declaration_at, draw_death_overlay,
    DEATH_NEW_RUN_RECT, DRAW_CONFIRM_RECT, DRAW_CANCEL_RECT,
    draw_draw_warning,
)
from solitaireplus.games.poker.card_art import poker_card_fronts, poker_card_back
from solitaireplus.games.poker.holdem_ui import (
    draw_texas_holdem, get_texas_holdem_action, get_holdem_bet_amount,
    reset_texas_holdem_ui_session, get_holdem_npc_delay, get_holdem_street_delay,
    get_holdem_next_hand_delay, is_holdem_auto_deal_enabled,
    handle_holdem_options_click,
    handle_holdem_manual_bet_click, handle_holdem_manual_bet_key,
    update_holdem_bet_slider, drag_holdem_bet_slider, stop_holdem_bet_slider_drag,
    clear_holdem_manual_bet,
    holdem_log_history, add_holdem_chat_message, toggle_holdem_options,
)
from solitaireplus.games.poker.holdem_ui_state import (
    holdem_options_rect, holdem_exit_rect, holdem_next_hand_rect,
    get_holdem_fonts,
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

STARTING_STACK = 2500
SMALL_BLIND = 10


@dataclass
class SaloonRun:
    table: object
    progression: object = field(default_factory=RunProgression)
    career_event: object = None
    social_world: SaloonSocial = field(default_factory=SaloonSocial)
    table_talk: TableTalk = field(default_factory=TableTalk)
    drama: SaloonDrama = field(default_factory=SaloonDrama)
    drama_deadline: int = 0
    drama_result_until: int = 0
    chat_open: bool = False
    chat_mode: str = "direct"
    roster_config: dict = field(default_factory=dict)
    roster_selector: object = None
    target_index: int = 0
    subject_index: int = 1
    dialog_hand: int = -1
    dialog_count: int = 0
    npc_at: int = 0
    street_at: int = 0
    next_hand_at: int = 0
    win_sound_at: int = 0
    settled_hand: int = 0
    status: str = field(default_factory=lambda: dialogue_message('status_notices','initial_status','Read the outlaws. Keep your blunders down.',preview=True))
    status_until: int = 0
    chat_feed: ScrollFeed = field(default_factory=ScrollFeed)
    log_feed: ScrollFeed = field(default_factory=ScrollFeed)
    dialogue_feed: DialogueFeed = field(default_factory=DialogueFeed)
    ambient_cadence: AmbientCadence = field(default_factory=AmbientCadence)
    drama_cadence: AmbientCadence = field(default_factory=AmbientCadence)
    fold_streak: int = 0
    fold_this_hand: bool = False
    declaration_pending: bool = False
    last_draw_hand: int = 0
    duel: Shootout | None = None
    pending_draw: int | None = None
    draw_warning_lines: tuple[str,str] | None = None
    challenges: ChallengeHistory = field(default_factory=ChallengeHistory)
    reputation: GunfightReputation = field(default_factory=GunfightReputation)
    dead: bool = False
    victory: bool = False
    duels_won: int = 0
    dealer_panel: DealerPanel = field(default_factory=DealerPanel)
    dealer_social: DealerSocial = field(default_factory=DealerSocial)
    dealer_dispute: DealerDispute | None = None
    dealer_rng: random.Random = field(default_factory=random.Random)
    started: bool = False
    last_blunder_meter: int = 0
    last_blunder_reaction_hand: int = -1

    @property
    def game(self):
        return self.table.engine


class _Runtime:
    run: SaloonRun | None = None


_runtime = _Runtime()


def _sound(name: str):
    # The app's audio manager owns volume, mute and cached sound assets.
    try:
        sounds.audio.play_sound(name)
    except (pygame.error, OSError, KeyError, AttributeError):
        pass


def _chips():
    _sound(random.choice(('poker_chips_1', 'poker_chips_2', 'poker_chips_3')))


def _announce(message: str, duration_ms: int = 4000):
    if _runtime.run is not None:
        _runtime.run.status = message
        _runtime.run.status_until = pygame.time.get_ticks() + min(duration_ms, 5300)


def _publish_chat(speaker, message):
    add_holdem_chat_message(None if speaker=='Saloon' else speaker,
                            f'Saloon: {message}' if speaker=='Saloon' else message)


def _log(speaker, message, *, urgent=False, ambient=False, identity=None, exchange=False):
    if not message:
        return
    run = _runtime.run
    if run is None:
        _publish_chat(speaker, message)
        return
    # The journal and gameplay retain the original event/hand; only display waits.
    kind='narration' if speaker=='Saloon' else 'dialogue'
    run.table.controller.journal.record(run.game.hand_number,kind,f'{speaker}: {message}')
    # Resolve an unambiguous NPC speaker so delayed lines can be archived
    # when that speaker leaves. Explicit identities override first-name matching.
    if identity is None:
        matches=[i for i,row in zip(run.table.controller.npc_ids,run.game.npcs) if short_name(row)==speaker]
        identity=matches[0] if len(matches)==1 else None
    run.dialogue_feed.post(speaker,message,pygame.time.get_ticks(),_publish_chat,
                           urgent=urgent or speaker=='Saloon',ambient=ambient,identity=identity,exchange=exchange)


def _check_blunder_thresholds():
    run=_runtime.run
    if run is None: return
    mistakes=run.table.controller.social.participants[run.table.controller.player_id].mistakes
    crossed=crossed_blunder_thresholds(run.last_blunder_meter,mistakes)
    run.last_blunder_meter=mistakes
    for level in crossed:
        fallback=('DANGER: Your blunders may provoke a revolver duel.' if level==100
                  else 'WARNING: the table is watching your every move.')
        _log('Saloon',dialogue_message('saloon_events',f'warning_{level}',fallback),urgent=True)


def _optional_west_sound(filename):
    """Asset hook: copy WAV into assets/wild_west/sfx/ when ready.

    Optional sounds never affect action logic or crash on absent mixer/assets.
    """
    path = paths.asset('wild_west', 'sfx', filename)
    if not path.is_file():
        return False
    try:
        if pygame.mixer.get_init():
            sound = pygame.mixer.Sound(str(path))
            sound.set_volume(sounds.audio.sfx_volume)
            sound.play()
            return True
    except (pygame.error, OSError, AttributeError):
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


def start(config=None, previous_panel=None, *, career_event=None):
    """Start a fresh in-app Wild West run, using fixed chips (no career buy-in)."""
    # The player always gets their own private engine/session; opponents are
    # copied since PokerTableReads and AI can annotate NPC dictionaries.
    from solitaireplus.games.poker.wild_west_roster import load_roster, select_roster
    config = load_roster() if config is None else config
    outlaw_records = select_roster(config)
    if config['mode']=='random':
        config=dict(config,preview_ids=[npc['id'] for npc in outlaw_records])
    # Keep authored roster names intact; all runtime speaker labels use first names.
    for npc in outlaw_records:
        npc["full_name"]=npc.get("name","Outlaw")
        npc["name"]=short_name(npc)
    poker = create_wild_west_table(
        outlaw_records, starting_stack=STARTING_STACK, small_blind=SMALL_BLIND,
        npc_ids=[npc['id'] for npc in outlaw_records], engine_factory=WildWestDealingGame,
    )
    game = poker.engine
    game.wild_west_mode = True
    game.dealing_style = load_style()
    # The native Quick Chat popup is replaced by the saloon dialogue system.
    game.quick_chat_enabled = False
    game.career_session_rated = False
    game.learning_store = None
    _reset_ui()
    reset_message_rotation()
    _runtime.run = SaloonRun(poker, roster_config=config, career_event=career_event)
    game.wild_west_progression = _runtime.run.progression
    game.wild_west_career = career_event is not None
    poker.controller.progression = _runtime.run.progression
    _runtime.run.dealer_social.journal = poker.controller.journal
    if previous_panel is not None:
        _runtime.run.dealer_panel.assistance = previous_panel.assistance
        _runtime.run.dealer_panel.feedback = previous_panel.feedback
    active = set(poker.controller.npc_ids)
    for row in outlaw_records:
        for other, value in row['relationships'].items():
            if other in active:
                _runtime.run.social_world.relationships[row['id'], other] = value
    poker.controller.player_display_name = state.player_name or "You"
    _runtime.run.reputation.initialize(poker)
    state.current_state = state_names.STATE_WILD_WEST_HOLDEM
    return True


def _start_dealer_run():
    if _runtime.run is None or _runtime.run.started:
        return
    if _runtime.run.career_event is not None:
        from solitaireplus.games.poker.wild_west_career import begin_attempt
        if not begin_attempt(_runtime.run.career_event):
            _runtime.run.dealer_panel.mode='setup'
            _runtime.run.dealer_panel.note='Career run requires sufficient cash and a saved attempt. Check your profile/save.'
            return
    if not _runtime.run.game.start_hand():
        raise RuntimeError('Could not deal Wild West opening hand')
    _runtime.run.started = True
    _runtime.run.table.controller.boosts = _runtime.run.progression.begin()
    _begin_hand()


def _begin_hand():
    if _runtime.run is None:
        return
    _runtime.run.npc_at = _runtime.run.street_at = _runtime.run.next_hand_at = 0
    _runtime.run.dialog_hand = _runtime.run.game.hand_number
    _runtime.run.dialog_count = 0
    _runtime.run.chat_open = False
    _runtime.run.fold_this_hand = False
    _runtime.run.declaration_pending = False
    _runtime.run.pending_draw = None
    _runtime.run.challenges.pending = None
    _runtime.run.dealer_dispute = None
    _runtime.run.dealer_panel.reset_input()
    _runtime.run.dealer_panel.note = ""
    _runtime.run.settled_hand = 0
    _runtime.run.win_sound_at = 0
    state.holdem_bet_fraction = 0.0
    clear_holdem_manual_bet()
    _runtime.run.table_talk.begin_hand(_runtime.run.game.hand_number)
    _runtime.run.table.controller.psychology.begin_hand(_runtime.run.table)
    _sound('card_draw')


def _maybe_ambient(now):
    run = _runtime.run
    if run is None:
        return
    g = run.game
    active = (run.started and not g.hand_complete and g.deal is None and
              not any((run.chat_open,run.dealer_panel.mode,run.dead,run.victory,
                       run.duel,run.pending_draw is not None,run.declaration_pending,
                       run.challenges.pending,run.drama.pending,g.recap_open,
                       state.holdem_options_open)))
    if not run.ambient_cadence.ready(g.hand_number,now,active=active,
            busy=run.dialogue_feed.busy or now<run.dialogue_feed.next_at):
        return
    from solitaireplus.games.poker.wild_west_drinking import drink_line
    drunk=run.table.controller.drinking.ambient(run.table)
    if drunk:
        identity,key=drunk
        speaker=next((short_name(row) for row in g.npcs if row.get('id')==identity),identity)
        _log(speaker,drink_line(run.table,identity,key),ambient=True,identity=identity)
        return
    prior=dict(_runtime.run.social_world.relationships)
    event = _runtime.run.social_world.on_new_hand(_runtime.run.table)
    if event:
        identity=_runtime.run.social_world.last_speaker
        speaker=next((npc['name'] for npc in _runtime.run.game.npcs if npc.get('id')==identity),'Saloon')
        utterance=event
        # Legacy lines may begin with the speaker's name; new lines need no prefix.
        full=next((npc.get('full_name',speaker) for npc in _runtime.run.game.npcs if npc.get('id')==identity),speaker)
        for prefix in (full+': ',speaker+': ',speaker.split()[0]+': '):
            if utterance.startswith(prefix):
                utterance=utterance[len(prefix):]
                break
        _log(speaker, utterance,ambient=True,identity=identity)
        world=_runtime.run.social_world
        by_id={npc['id']:npc['name'] for npc in _runtime.run.game.npcs}
        for pair,score in world.relationships.items():
            previous=prior.get(pair,50)
            if score!=previous:
                a,b=pair
                _runtime.run.table.controller.journal.record(_runtime.run.game.hand_number,'relationship',
                    f'{by_id.get(a,a)} → {by_id.get(b,b)}: {previous} → {score}')



def _report_settlement():
    if _runtime.run is None or not _runtime.run.started or not _runtime.run.game.hand_complete:
        return
    g = _runtime.run.game
    if _runtime.run.settled_hand == g.hand_number:
        return
    _runtime.run.settled_hand = g.hand_number
    _runtime.run.table.controller.psychology.settle(_runtime.run.table, _runtime.run.social_world)
    _runtime.run.table.controller.drinking.settle(g.hand_number)
    if not _runtime.run.fold_this_hand:
        _runtime.run.fold_streak = 0
    for idx, npc_id in enumerate(_runtime.run.table.controller.npc_ids):
        if idx < len(g.npc_busted) and g.npc_busted[idx]:
            participant=_runtime.run.table.controller.social.participants[npc_id]
            if participant.alive:
                _runtime.run.table.controller.journal.record(g.hand_number,'elimination',g.npcs[idx]['name'])
            _runtime.run.table.controller.npc_fates.setdefault(npc_id,{'cause':'busted','killer':None})
            participant.alive = False
    if g.player_busted:
        _runtime.run.table.controller.social.participants[_runtime.run.table.controller.player_id].alive = False
    _runtime.run.table.controller.social.finished = (
        len(_runtime.run.table.controller.social.surviving_ids()) <= 1
    )
    _runtime.run.table.controller.journal.record(g.hand_number,'hand','Hand settled')
    _sound('card_flip')
    if 0 in g.winner_indexes and not _runtime.run.dead:
        _runtime.run.progression.award("hand",g.hand_number)
        _runtime.run.win_sound_at = pygame.time.get_ticks() + 450
    if g.player_busted:
        _announce('Career event failed. Return to Career.' if _runtime.run.career_event else dialogue_message('status_notices','eliminated','You have been eliminated. NEW RUN starts fresh.'), 5300)
    elif g.all_npcs_busted() and not _runtime.run.dead:
        _runtime.run.progression.award("victory")
        _announce(dialogue_message('notifications','last_outlaw','LAST OUTLAW STANDING!')+(' Return to Career.' if _runtime.run.career_event else ' NEW RUN starts fresh.'), 5300)
    else:
        _announce(dialogue_message('status_notices','hand_settled','Hand settled. Deal again when ready.'), 3000)



def _drama_event(event):
    """Existing chat/status and sound hooks, with no generated creative lines."""
    run=_runtime.run
    a=run.drama.name(run.table,event.source)
    b=run.drama.name(run.table,event.target)
    helper=run.drama.name(run.table,event.helper) if event.helper else ''
    labels={
        'bond':f'{a} / {b}: friendship improving',
        'alliance':f'{a} / {b}: alliance strengthening',
        'friction':f'{a} / {b}: friction',
        'argument':f'{a} / {b}: argument',
        'warning':f'{a} / {b}: dispute escalating',
        'standoff':f'{a} / {b}: standoff',
        'mediated':f'{helper}: mediated {a} / {b}',
        'defended':f'{helper} defended {b}',
        'stand_down':f'{a} / {b}: stood down',
        'gunfight':f'{a} survived; {b} eliminated',
    }
    # Optional custom NPC responses take priority over the category file.
    from solitaireplus.games.poker.wild_west_reactions import npc_record
    actor=event.helper if event.kind in ('mediated','defended') and event.helper else event.source
    record=npc_record(run.table,actor)
    variants=record.get('responses',{}).get('drama_'+event.kind)
    fields=dict(source=a,target=b,helper=helper,player=run.table.controller.player_display_name)
    custom=run.table.controller.dialogue_rotation.select(actor,'drama_'+event.kind,variants or [])
    line=format_line(custom,**fields) if custom else dialogue_message('npc_dynamics',event.kind,
        '[NPC '+event.kind.upper()+' - PLACEHOLDER]',**fields)
    _log(run.drama.name(run.table,actor),line,urgent=event.kind in ('warning','standoff','stand_down','gunfight'),identity=actor)
    _announce(labels.get(event.kind,event.kind),4700)


def _advance_drama(now):
    run=_runtime.run
    if run is None or run.game.recap_open or state.holdem_options_open:
        return False
    if run.drama.pending is not None or now<run.drama_result_until:
        return True
    departure = run.table.controller.psychology.maybe_depart(run.table)
    if departure:
        name = run.drama.name(run.table,departure)
        _log(name,dialogue_message('saloon_events','departure','[DEPARTURE - PLACEHOLDER]',name=name,player=run.table.controller.player_display_name),urgent=True,identity=departure)
        _log('Saloon', dialogue_message('status_notices','departure_log','{name}: left the table.',name=name))
        _announce(dialogue_message('status_notices','departure_status','{name} left with remaining chips.',name=name), 3000)
        if run.started and not run.dead and not run.game.player_busted and run.game.all_npcs_busted():
            run.progression.award("victory")
            run.victory=True
        run.drama_result_until = now + 3000
        run.next_hand_at = 0
        return True
    event=run.drama.advance(run.table,run.social_world,allow_ambient=run.drama_cadence.ready(
        run.game.hand_number,now,busy=run.dialogue_feed.busy or now<run.dialogue_feed.next_at))
    if event:
        _drama_event(event)
        if event.kind=='standoff':
            run.drama_deadline=now+12000
            run.next_hand_at=0
            run.chat_open=False
            stop_holdem_bet_slider_drag()
            _optional_west_sound('revolver_draw.wav')
            return True
        if event.kind in ('argument','warning','mediated','defended','stand_down'):
            # Briefly keep the event visible before auto-dealing another hand.
            run.drama_result_until=now+1800
            run.next_hand_at=0
            return True
    return False


def _resolve_drama(choice,now):
    run=_runtime.run
    if run is None:
        return
    event=run.drama.resolve(run.table,run.social_world,choice)
    run.drama_deadline=0
    if event:
        _drama_event(event)
        if event.kind=='gunfight':
            _optional_west_sound('revolver_shot.wav')
        else:
            _sound('button_click')
        if run.started and not run.dead and not run.game.player_busted and run.game.all_npcs_busted():
            run.progression.award("victory")
            run.victory=True
        run.drama_result_until=now+3000
        run.next_hand_at=0


def _next_hand():
    if _runtime.run is None or (not _runtime.run.game.hand_complete and not _runtime.run.dead and not _runtime.run.victory):
        return
    _report_settlement()
    if _runtime.run.dead or _runtime.run.victory or _runtime.run.game.player_busted or _runtime.run.game.all_npcs_busted():
        if _runtime.run.career_event is not None:
            _exit()
            return
        _runtime.run.progression.flush()
        start(_runtime.run.roster_config,_runtime.run.dealer_panel)
        return
    if _advance_drama(pygame.time.get_ticks()):
        return
    if _runtime.run.game.start_hand():
        _begin_hand()


def _exit():
    # Resolve the explicit Career token only; standalone never touches Career.
    run=_runtime.run
    if run is not None:
        _report_settlement()
        run.progression.flush()
        if run.career_event is not None:
            from solitaireplus.games.poker.wild_west_career import finish
            finish(run.career_event, run.started, not run.dead and not run.game.player_busted and (run.victory or run.game.all_npcs_busted()))
            _runtime.run=None
            _reset_ui()
            return
    _runtime.run = None
    _reset_ui()
    free_play.leave_free_play_game()
    state.current_state = state_names.STATE_FREE_PLAY_SELECT


def _selected_targets(target_index, aggressor):
    if _runtime.run is None:
        return [], False
    return armed_responder_indices(_runtime.run.table, _runtime.run.social_world, _runtime.run.reputation,
                                    target_index, aggressor)


def _request_draw(target_index):
    """Unprovoked attacks require an informed, explicit second click."""
    if _runtime.run is None or not 0 <= target_index < len(_runtime.run.game.npcs):
        return False
    if _runtime.run.game.npc_busted[target_index]:
        return False
    if _runtime.run.reputation.rounds <= 0:
        _announce(dialogue_message('status_notices','empty_revolver_talk','Your revolver is empty. Use Saloon Talk to reload.'))
        return False
    if _runtime.run.last_draw_hand >= _runtime.run.game.hand_number or not _runtime.run.reputation.can_confront(_runtime.run.game.hand_number):
        _announce(dialogue_message('confrontations', 'recovery',
                  'Your hands are still shaking. Let a full hand pass before another confrontation.'))
        return False
    targets, unprovoked = _selected_targets(target_index, 'player')
    if unprovoked:
        _runtime.run.pending_draw = target_index
        name=_runtime.run.game.npcs[target_index].get('name','Outlaw')
        rounds=_runtime.run.reputation.rounds
        _runtime.run.draw_warning_lines=(
            dialogue_message('confrontations','unprovoked_warning','You have not earned a personal duel with {name}. Drawing now will provoke {count} armed outlaw(s). One miss may end your run.',name=name,count=len(targets),rounds=rounds),
            dialogue_message('notifications','shots_remaining','Rounds remaining: {rounds}/6',rounds=rounds))
        _runtime.run.chat_open = False
        _sound('button_click')
        return True
    return _begin_duel(target_index, 'player')


def _begin_duel(target_index: int, aggressor: str):
    if _runtime.run is None or _runtime.run.dead or _runtime.run.victory or _runtime.run.duel is not None:
        return False
    g = _runtime.run.game
    if _runtime.run.reputation.rounds <= 0 and aggressor == 'player':
        _announce(dialogue_message('status_notices','empty_revolver_draw','Your revolver is empty. Reload before drawing.'))
        return False
    if _runtime.run.last_draw_hand >= g.hand_number or not _runtime.run.reputation.can_confront(g.hand_number):
        if aggressor == 'player':
            _announce(dialogue_message('confrontations', 'recovery',
                      'Your hands are still shaking. Let a full hand pass before another confrontation.'))
        return False
    indices, unprovoked = _selected_targets(target_index, aggressor)
    if not indices:
        return False
    social = _runtime.run.table.controller.social
    player = social.participants[_runtime.run.table.controller.player_id]
    try:
        _runtime.run.reputation.start(g.hand_number, aggressor=aggressor, unprovoked=unprovoked)
    except ValueError:
        return False
    if aggressor == 'player':
        _log('You',player_line(_runtime.run.table.controller,ACTION_BY_KEY['draw_revolver'],
                               **dialogue_fields(_runtime.run.table,_runtime.run.table.controller.npc_ids[target_index])),urgent=True)
        _runtime.run.table.controller.psychology.break_truce(_runtime.run.table, _runtime.run.table.controller.npc_ids[target_index])
    now = pygame.time.get_ticks()
    _runtime.run.duel = Shootout(
        target_indices=indices, names={i: g.npcs[i].get('name', 'Outlaw') for i in indices},
        aggressor=aggressor, started_ms=now, player_level=1 + _runtime.run.duels_won // 2,
        trust=player.trust, tension=social.tension,
        notoriety=_runtime.run.reputation.notoriety, ammo=_runtime.run.reputation.rounds,
        unprovoked=unprovoked,
        profiles={i:_runtime.run.table.controller.effective_confrontation_profile(_runtime.run.table.controller.npc_ids[i]) for i in indices},
        identities={i:_runtime.run.table.controller.npc_ids[i] for i in indices},
        miss_protection=_runtime.run.progression.boosts.has(5) and not _runtime.run.progression.miss_used,
        rocket_launcher=_runtime.run.progression.boosts.has(10),
        expanded_window=(_runtime.run.progression.boosts.has(6) or any(_runtime.run.table.controller.drinking.state(_runtime.run.table.controller.npc_ids[i]).level>20 for i in indices)),
    )
    _runtime.run.last_draw_hand = g.hand_number
    _runtime.run.dealer_social.log(g.hand_number,'gunfight',target_index+1)
    _runtime.run.chat_open = False
    _runtime.run.pending_draw = None
    if unprovoked:
        social.adjust_tension(25)
        for idx in indices:
            social.participants[_runtime.run.table.controller.npc_ids[idx]].adjust_distrust(
                _runtime.run.table.controller.player_id, 20)
        _log('Saloon', dialogue_message('notifications','table_warn',
             'The remaining outlaws are on their feet, revolvers drawn.'),urgent=True)
    else:
        name = g.npcs[target_index].get('name', 'Outlaw')
        if aggressor == 'npc':
            _log('Saloon', dialogue_message('confrontations', 'npc_draw',
                 '{name} draws on you!', name=name),urgent=True)
        else:
            _log('Saloon', dialogue_message('confrontations', 'player_draw',
                 'You draw your revolver on {name}!', name=name),urgent=True)
    if not _optional_west_sound('revolver_draw.wav'):
        _sound('button_click')
    return True


def _challenge_line(run, identity, key, fallback):
    from solitaireplus.games.poker.wild_west_reactions import npc_record
    name=npc_record(run.table,identity).get('name',identity)
    fields=dict(name=name,player=run.table.controller.player_display_name)
    custom=run.table.controller.dialogue_rotation.select(identity,'challenge_'+key,
        npc_record(run.table,identity).get('responses',{}).get('challenge_'+key,[]))
    return format_line(custom,**fields) if custom else dialogue_message('challenge_dialogue',key,fallback,**fields)


def _open_challenge(target_index, now):
    run = _runtime.run
    warning = run.challenges.open(run.table,run.reputation,target_index,now)
    if warning is None:
        return False
    run.chat_open = False
    run.npc_at = run.street_at = 0
    stop_holdem_bet_slider_drag()
    clear_holdem_manual_bet()
    name = run.game.npcs[target_index]['name']
    _log(name,_challenge_line(run,warning.npc_id,'warning','[NPC CONFRONTATION WARNING - PLACEHOLDER]'),urgent=True)
    run.table.controller.journal.record(run.game.hand_number,'confrontation',f'{name}: warning')
    return True


def _resolve_challenge(choice, now):
    run = _runtime.run
    warning = run.challenges.pending
    if warning is None:
        return
    outcome = run.challenges.resolve(choice,now)
    idx = warning.target_index
    if run.game.hand_number != warning.hand or run.game.npc_busted[idx] or run.game.hand_complete:
        return
    name = run.game.npcs[idx]['name']
    if choice=='apologize' and not warning.timed_out(now):
        result=speak(run.table,'apologize',warning.npc_id)
        _log('You',result.player_line,urgent=True)
        _log(name,result.reply_line,urgent=True,identity=warning.npc_id)
        run.reputation.change_tension(warning.npc_id,min(0,result.distrust_delta))
    if outcome=='calmed':
        factor=run.progression.boosts.social('apologize')
        run.reputation.change_tension(warning.npc_id,-round(12*factor))
        run.table.controller.social.adjust_tension(-round(6*factor))
        _log(name,_challenge_line(run,warning.npc_id,'calmed','[NPC ACCEPTS APOLOGY - PLACEHOLDER]'),urgent=True,identity=warning.npc_id)
        run.table.controller.journal.record(run.game.hand_number,'confrontation',f'{name}: confrontation defused')
        _announce(dialogue_message('status_notices','backed_down','{name} backed down.',name=name),3500)
        _sound('button_click')
    elif outcome=='duel':
        if choice=='apologize' and not warning.timed_out(now):
            _log(name,_challenge_line(run,warning.npc_id,'rejected','[NPC REJECTS APOLOGY - PLACEHOLDER]'),urgent=True,identity=warning.npc_id)
        _begin_duel(idx,'npc')


def _fire_duel_timeout():
    if _runtime.run is None or _runtime.run.duel is None or _runtime.run.duel.phase != 'aim':
        return
    _runtime.run.duel.fail(pygame.time.get_ticks())
    _optional_west_sound('fatal_outcome.wav')


def _player_weapon_sound(action, rocket):
    if rocket:
        # Author-provided rocket_shot/rocket_kill take precedence. The
        # original optional names remain compatible with earlier installs.
        for filename in (f"rocket_{action}.wav", f"rocket_launcher_{action}.wav"):
            if _optional_west_sound(filename):
                return True
    fallback={"shot":"revolver_shot.wav","kill":"revolver_kill.wav",
              "miss":"revolver_miss.wav","reload":"revolver_reload.wav"}
    return _optional_west_sound(fallback[action])


def _fire_duel():
    if _runtime.run is None or _runtime.run.duel is None or _runtime.run.duel.phase != 'aim':
        return
    duel = _runtime.run.duel
    shot = duel.fire(pygame.time.get_ticks())
    if shot.outcome == 'ignored':
        return
    _runtime.run.reputation.rounds = duel.ammo
    if not _player_weapon_sound('shot',duel.rocket_launcher):
        _sound('button_click')
    if shot.outcome == 'hit':
        name = duel.names[shot.target_index]
        # Eliminate immediately on a successful shot. Keep committed chips in
        # the poker pot, even if additional armed outlaws remain.
        if not _runtime.run.game.npc_busted[shot.target_index]:
            npc_id = eliminate_gunned_npc(_runtime.run.table, shot.target_index, killer=_runtime.run.table.controller.player_id)
            _runtime.run.progression.award("kill",npc_id)
            if duel.hit and _runtime.run.game.all_npcs_busted() and not _runtime.run.game.player_busted:
                _runtime.run.progression.award("victory")
            _runtime.run.reputation.register_kill(_runtime.run.table, npc_id, duel.aggressor)
            _runtime.run.table.controller.psychology.witness_elimination(_runtime.run.table, _runtime.run.social_world, npc_id, duel.aggressor)
            _runtime.run.table.controller.journal.record(_runtime.run.game.hand_number,'elimination',name)
            _log('Saloon', dialogue_message('confrontations', 'gunfight_hit',
                 '{name} falls to your shot.', name=name))
            _player_weapon_sound('kill',duel.rocket_launcher)
        if duel.phase == 'result' and not duel.hit:
            _optional_west_sound('fatal_outcome.wav')
    elif shot.outcome=='spared':
        _runtime.run.progression.miss_used=True
        _announce('First missed shot protection consumed.',4500)
        _player_weapon_sound('miss',duel.rocket_launcher)
        return
    else:
        _player_weapon_sound('miss',duel.rocket_launcher)
        _optional_west_sound('fatal_outcome.wav')
    if duel.phase == 'result' and not duel.hit:
        _announce(dialogue_message('confrontations', 'gunfight_loss',
                   'An armed outlaw returned fire. Your run is over.'), 4500)


def _resolve_duel():
    if _runtime.run is None or _runtime.run.duel is None:
        return
    duel = _runtime.run.duel
    if duel.spared:
        _runtime.run.duel=None
        return
    _runtime.run.dealer_social.log(_runtime.run.game.hand_number,'gunfight_survived' if duel.hit else 'gunfight_lost',0)
    for index in sorted(duel.hit_indices):
        _log('Saloon',dialogue_message('confrontations','gunfight_killed',
             '{name} is dead. The survivors go quiet.',name=duel.names[index]))
    if not duel.hit:
        _runtime.run.dead = True
        _runtime.run.table.controller.social.participants[_runtime.run.table.controller.player_id].alive = False
        _runtime.run.table.controller.social.finished = True
        _log('Saloon', dialogue_message('confrontations', 'gunfight_loss',
             'An armed outlaw returned fire. Your run is over.'))
        _announce(dialogue_message('notifications','run_over', 'Your run ends here.'), 5000)
    else:
        _runtime.run.duels_won += 1
        _runtime.run.reputation.confrontations_won += 1
        _runtime.run.table.controller.social.adjust_tension(8)
        _log('Saloon', dialogue_message('confrontations', 'gunfight_win',
             'You survived. The remaining outlaws watch you carefully.'))
        _announce(dialogue_message('status_notices','gunfight_survived','Gunfight survived. Your notoriety has increased.'), 3600)
        if _runtime.run.game.all_npcs_busted():
            _runtime.run.victory = True
            _runtime.run.progression.award("victory")
            _announce(dialogue_message('notifications', 'last_outlaw',
                      'LAST OUTLAW STANDING!'), 5200)
    _runtime.run.duel = None


def _refresh_outlaw_ai():
    if _runtime.run is None:
        return
    social = _runtime.run.table.controller.social
    for i, npc_id in enumerate(_runtime.run.table.controller.npc_ids):
        if _runtime.run.game.npc_busted[i]:
            continue
        npc = _runtime.run.game.npcs[i]
        distrust = min(100, social.participants[npc_id].distrust.get(_runtime.run.table.controller.player_id, 50) + _runtime.run.dealer_social.grudges.get(npc_id, 0) // 3)
        base = npc.get('base_personality','balanced')
        if (distrust >= 82 or (_runtime.run.reputation.notoriety >= 60 and distrust >= 66)) and social.tension >= 58:
            npc['game_personality'] = 'aggressive' if base != 'timid' else 'opportunist'
        elif distrust >= 67 and social.tension >= 40:
            npc['game_personality'] = 'escalator' if base != 'timid' else base
        else:
            npc['game_personality'] = base
        npc['game_personality'] = _runtime.run.table.controller.psychology.personality(_runtime.run.table, npc_id, npc['game_personality'])


def _act(command):
    if _runtime.run is None:
        return False
    game = _runtime.run.game
    if _runtime.run.dead or _runtime.run.victory or _runtime.run.duel or _runtime.run.declaration_pending or _runtime.run.pending_draw is not None or game.deal is not None or not _runtime.run.started:
        return False
    if not game.can_player_act_now():
        _announce(dialogue_message('status_notices','wait_turn','Wait for your turn.'))
        return False
    if command in ('bet', 'raise'):
        # When the rightmost production button says ALL IN for a player who
        # can only cover a call, it must use player_call, not player_raise.
        due = game.get_player_amount_to_call()
        if due > 0 and due >= game.player_stack:
            command = 'call'
        # Bad raises and bets reach the rules layer to register blunders.
    wager = get_holdem_bet_amount(game) if command in ('bet','raise') else 0
    accepted, msg = resolve_player_action(_runtime.run.table, command, wager)
    reactions = record_player_etiquette(_runtime.run.table, command, accepted, msg)
    if not accepted and msg.startswith(('Illegal check!', 'Illegal call!', 'Illegal wager!')):
        _runtime.run.reputation.after_blunder(_runtime.run.table)
    if not accepted:
        _announce(msg)
        if msg.startswith(('Illegal check!', 'Illegal call!', 'Illegal wager!')):
            _sound('poker_check')
            _runtime.run.table.controller.journal.record(game.hand_number,'blunder',msg)
            key='blunder_'+('wager' if command in ('bet','raise') else command)
            prefix,_,consequence=msg.partition(' BLUNDER:')
            _log('Saloon',dialogue_message('blunders',key,prefix)+' BLUNDER:'+consequence,urgent=True)
            # Avoid a chorus after every invalid click. Every actual penalty
            # remains recorded; authored reaction lines are used once per hand.
            if _runtime.run.last_blunder_reaction_hand!=game.hand_number and reactions:
                _runtime.run.last_blunder_reaction_hand=game.hand_number
                for comment in reactions:
                    disposition=comment.split(' opponent',1)[0]
                    _log('Outlaws',dialogue_message('saloon_events','blunder_reaction',
                         '[BLUNDER REACTION - PLACEHOLDER]',disposition=disposition),urgent=True)
            _check_blunder_thresholds()
        return False
    if command == 'fold' and not _runtime.run.fold_this_hand:
        _runtime.run.fold_this_hand = True
        _runtime.run.fold_streak += 1
        complaint = register_fold(_runtime.run.table, _runtime.run.fold_streak)
        if complaint:
            _runtime.run.reputation.after_fold_pressure(_runtime.run.table, _runtime.run.fold_streak)
        if complaint:
            _log('Saloon', complaint)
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
    _runtime.run.npc_at = 0  # Late update schedules exactly one NPC turn.
    if not (command == 'fold' and _runtime.run.fold_streak >= 4):
        _announce(msg, 2200)
    _maybe_ambient(pygame.time.get_ticks())
    return True


def _play_tune(song):
    import json
    from pathlib import Path
    if song not in SONG_IDS: return
    try:
        config=json.loads(paths.data('wild_west_song_audio.json').read_text(encoding='utf-8'))
        supplied=config.get(song,'')
        if not isinstance(supplied,str) or not supplied.strip() or Path(supplied).is_absolute(): return
        root=paths.asset().resolve()
        path=(root/supplied).resolve()
        if not path.is_relative_to(root) or not path.is_file() or path.suffix.lower() not in ('.wav','.ogg','.mp3','.flac'): return
        audio=sounds.audio
        key='wild_west_whistle_'+song
        audio.load_sound(key,str(path))
        audio.play_sound(key)
    except (OSError,ValueError,TypeError,AttributeError,pygame.error):
        pass


def _table_talk(action,song=None):
    run=_runtime.run
    if run is None: return
    game=run.game
    if not table_available(run.table,action,can_speak(game.hand_number,run.dialog_hand,run.dialog_count),run.reputation,song):
        return
    try:
        result=run.table_talk.execute(run.table,run.reputation,action,song)
    except ValueError as exc:
        _announce(str(exc))
        return
    run.dialog_hand=game.hand_number
    run.dialog_count+=1
    _log('You',result.player_line,exchange=True)
    for reaction in result.reactions:
        speaker=next((short_name(npc) for npc in game.npcs if npc.get('id')==reaction.npc_id),reaction.npc_id)
        if reaction.reply: _log(speaker,reaction.reply,identity=reaction.npc_id)
    status=table_label('song_'+song) if song else table_label(action)
    if action=='buy_round': status+=f': ${result.spent}'
    _announce(status)
    if song: _play_tune(song)
    run.chat_open=False
    state.holdem_active_tab='chat'
    run.chat_feed.scroll=0
    state.holdem_chat_unread=False


def _talk(action_id):
    if _runtime.run is None:
        return
    game = _runtime.run.game
    idx = _runtime.run.target_index
    if action_id in TABLE_ACTIONS:
        _table_talk(action_id)
        return
    if action_id == 'draw_revolver':
        if idx>=0 and can_speak(game.hand_number,_runtime.run.dialog_hand,_runtime.run.dialog_count):
            _request_draw(idx)
        return
    if action_id == 'reload':
        if not can_speak(game.hand_number, _runtime.run.dialog_hand, _runtime.run.dialog_count):
            _announce(dialogue_message('status_notices','moves_used','You have used your 3 saloon moves for this hand.'))
            return
        if _runtime.run.reputation.reload():
            _runtime.run.dialog_count += 1
            _player_weapon_sound('reload',_runtime.run.progression.boosts.has(10))
            _log('Saloon', dialogue_message('confrontations','reload',
                 'You reload your revolver. Six rounds ready.'))
            _announce(dialogue_message('status_notices','reload_done','Revolver reloaded: 6 rounds.'))
            _runtime.run.chat_open = False
        else:
            _announce(dialogue_message('confrontations','full_ammo',
                      'Your revolver is already fully loaded.'))
        return
    if not can_speak(game.hand_number, _runtime.run.dialog_hand, _runtime.run.dialog_count):
        _announce(dialogue_message('status_notices','moves_used','You have used your 3 saloon moves for this hand.'))
        return
    if action_id != 'buy_round' and (idx < 0 or idx >= len(game.npcs) or game.npc_busted[idx]):
        _announce(dialogue_message('status_notices','outlaw_absent','That outlaw is no longer at the table.'))
        return
    if action_id in DISCUSS_ACTIONS:
        from solitaireplus.games.poker.wild_west_saloon import influence
        run = _runtime.run
        try:
            listener=run.table.controller.npc_ids[idx]
            if run.subject_index < 0:
                raise ValueError('Choose a second surviving outlaw.')
            subject=run.table.controller.npc_ids[run.subject_index]
            line,reply,delta=influence(run.table,run.social_world,action_id,listener,subject)
            _log('You',line,exchange=True)
            _log(game.npcs[idx]['name'],reply,identity=listener)
            last=run.table.controller.journal.entries[-1]
            if last.detail.endswith('conversation refused'):
                _announce(last.detail)
            elif last.detail.endswith('(backfired)'):
                _announce(dialogue_message('status_notices','comment_backfired','Comment backfired. Listener distrust increased.'))
            else:
                _announce(f'Opinion of {game.npcs[run.subject_index]["name"]}: {delta:+d}')
        except (ValueError,IndexError) as exc:
            _announce(str(exc))
            return
        run.dialog_hand=game.hand_number
        run.dialog_count+=1
        run.chat_open=False
        state.holdem_active_tab='chat'
        run.chat_feed.scroll=0
        state.holdem_chat_unread=False
        return
    try:
        result = speak(_runtime.run.table, action_id, _runtime.run.table.controller.npc_ids[idx])
    except ValueError as exc:
        _announce(str(exc))
        return
    _runtime.run.dialog_hand = game.hand_number
    _runtime.run.dialog_count += 1
    action = ACTION_BY_KEY.get(action_id)
    if action_id in DIRECT_ADDITIONS:
        _runtime.run.reputation.change_tension(result.target_id,min(0,result.distrust_delta))
    if action is not None and result.accepted:
        _runtime.run.reputation.after_chat(_runtime.run.table.controller.npc_ids[idx],
                                  action_id, action.category, result.distrust_delta)
    _log('You', result.player_line,exchange=True)
    _log(game.npcs[idx].get('name', 'Outlaw'), result.reply_line,identity=result.target_id)
    _announce(result.status)
    _runtime.run.chat_open = False
    state.holdem_active_tab = 'chat'
    _runtime.run.chat_feed.scroll=0
    state.holdem_chat_unread = False


def _dealer_names():
    return {0: state.player_name or 'You', **{i+1:(npc.get('full_name',npc.get('name','Outlaw')) if not _runtime.run.started else short_name(npc)) for i,npc in enumerate(_runtime.run.game.npcs)}}


def _dealer_dialogue(kind,seat=None,preview=False):
    return dialogue_message('dealing', kind, '[' + kind.upper() + ' - PLACEHOLDER]',preview=preview,
                            name=_dealer_names().get(seat,'Table'),player=state.player_name or 'You')


def _dealer_incident(kind, seat=None):
    _runtime.run.dealer_social.log(_runtime.run.game.hand_number, kind, seat)
    # An unnoticed mistake is in the factual incident journal only.
    # An NPC dealer mistake is a factual notice, not the dealer insulting themself.
    if seat == 0:
        return
    speaker = 'Saloon' if kind == 'npc_error' else _dealer_names().get(seat,'Saloon')
    line=_dealer_dialogue(kind,seat)
    _log(speaker,line,urgent=True)
    return line


def _dealer_notice(kind, cheating=False):
    social = _runtime.run.dealer_social
    seat = social.notice(_runtime.run.table, _runtime.run.reputation, _runtime.run.dealer_rng, cheating=cheating,trick="expose" if kind=="exposed_card" else None)
    if seat is None:
        player = _runtime.run.table.controller.social.participants[_runtime.run.table.controller.player_id]
        player.adjust_mistakes(_runtime.run.progression.boosts.blunder(3))
        _dealer_incident(kind,0)
        # Undetected irregularities leave a record but do not fabricate NPC knowledge.
        return
    social.penalize(_runtime.run.table, _runtime.run.reputation, seat, cheating=cheating,
                    severity=2 if kind in ('skipped_burn','exposed_card') else 1)
    line=_dealer_incident(kind,seat)
    _runtime.run.dealer_dispute = DealerDispute(seat,kind,cheating,dialogue=line or '')
    # Loyal witnesses may support an honest dealer, but never knowingly excuse cheating.
    if not cheating:
        player_id=_runtime.run.table.controller.player_id
        for i,npc_id in enumerate(_runtime.run.table.controller.npc_ids,1):
            if i==seat or _runtime.run.game.npc_busted[i-1]:
                continue
            npc=_runtime.run.table.controller.social.participants[npc_id]
            if npc.alive and npc.distrust.get(player_id,50)<=20:
                _runtime.run.reputation.change_tension(_runtime.run.table.controller.npc_ids[seat-1],-3)
                _dealer_incident('defended',i)
                break


def _dealer_try_commit():
    game=_runtime.run.game
    if game.deal and game.deal.complete and not _runtime.run.dealer_dispute:
        if game.commit_deal():
            _runtime.run.dealer_panel.reset_input()
            _runtime.run.dealer_panel.note=''
            _runtime.run.npc_at=_runtime.run.street_at=0
            _sound('card_draw')
        else:
            _runtime.run.dealer_panel.note='Invalid distribution. Correct/reset deal; dealer chip passes next hand.'


def _dealer_resolve(response):
    dispute=_runtime.run.dealer_dispute
    deal=_runtime.run.game.deal
    if not dispute or not deal:
        return
    busted_deal=deal.complete and not deal.valid and not dispute.npc_dealer
    _runtime.run.dealer_social.resolve(_runtime.run.table,_runtime.run.reputation,dispute,response)
    _log('You',_dealer_dialogue(response,dispute.seat),urgent=True)
    if response=='redeal' or (dispute.cheating and response=='correct'):
        deal.redeal()
    elif response=='correct' or dispute.npc_dealer:
        deal.correct()
    _runtime.run.dealer_dispute=None
    if dispute.npc_dealer:
        # NPC engine may never proceed with invalid card counts, regardless of reply.
        deal.correct()
        deal.fill()
    _runtime.run.dealer_panel.note=''
    if busted_deal and response in ('correct','redeal'):
        _log('Saloon','Deal repair initiated. The dealer chip passes to the next live seat next hand.',urgent=True)
    _dealer_try_commit()
    _check_blunder_thresholds()


def _dealer_event(event,mouse):
    panel=_runtime.run.dealer_panel
    game=_runtime.run.game
    if panel.mode=='rewards':
        from solitaireplus.games.poker.wild_west_dealing_ui import SETUP_BACK
        if (event.type==pygame.KEYDOWN and event.key==pygame.K_ESCAPE) or (event.type==pygame.MOUSEBUTTONDOWN and event.button==1 and mouse and SETUP_BACK.collidepoint(mouse)):
            panel.mode='setup'
            _sound('button_click')
        return True
    if panel.mode=='roster':
        if event.type==pygame.KEYDOWN and event.key==pygame.K_ESCAPE:
            panel.mode='setup'
        elif event.type==pygame.MOUSEBUTTONDOWN and event.button==1 and mouse is not None:
            from solitaireplus.games.poker.wild_west_roster_ui import MODE_RECTS, ROWS, PREV, NEXT, BACK, APPLY, REROLL
            selector=_runtime.run.roster_selector
            before=(selector.mode,selector.page,tuple(selector.selected),tuple(selector.random_ids))
            action=roster_click(selector,mouse)
            after=(selector.mode,selector.page,tuple(selector.selected),tuple(selector.random_ids))
            if action or before!=after or any(rect.collidepoint(mouse) and mode==selector.mode for mode,rect in MODE_RECTS.items()):
                _sound('button_click')
            if action=='back':
                panel.mode='setup'
            elif action=='apply':
                start(_runtime.run.roster_selector.result(),panel,career_event=_runtime.run.career_event)
        return True
    if panel.mode in ('setup','settings','log'):
        if panel.mode in ('setup','settings') and event.type==pygame.MOUSEWHEEL:
            from solitaireplus.games.poker.wild_west_dealing_ui import DESCRIPTION_RECT
            if mouse and DESCRIPTION_RECT.collidepoint(mouse):
                panel.description_offset=max(0,min(panel.description_max,panel.description_offset-event.y))
            return True
        if panel.mode=='log' and event.type==pygame.MOUSEWHEEL:
            panel.log_offset=max(0,min(panel.log_max,panel.log_offset+event.y))
            return True
        if event.type==pygame.KEYDOWN and event.key==pygame.K_ESCAPE:
            if panel.mode=='setup':
                _exit()
            else:
                panel.mode=''
        elif event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
            if panel.mode=='setup' and mouse:
                from solitaireplus.games.poker.wild_west_dealing_ui import BOOST_BUTTON,REWARDS_BUTTON
                if BOOST_BUTTON.collidepoint(mouse):
                    store=_runtime.run.progression.store
                    if not store.set_boosts(not store.read()['boosts_enabled']):
                        panel.note='Could not save gameplay boost preference.'
                    _sound('button_click')
                    return True
                if REWARDS_BUTTON.collidepoint(mouse):
                    panel.mode='rewards'
                    _sound('button_click')
                    return True
            if panel.mode=='setup' and mouse and ROSTER_BUTTON.collidepoint(mouse):
                _sound('button_click')
                _runtime.run.roster_selector=RosterSelection(_runtime.run.roster_config,_runtime.run.table.controller.npc_ids)
                panel.mode='roster'
                return True
            from solitaireplus.games.poker.wild_west_dealing_ui import STYLE_RECTS, ASSISTANCE, PRACTICE, START, BACK, SETUP_BACK, HISTORY_FILTERS
            controls=([*STYLE_RECTS.values(),ASSISTANCE,SETUP_BACK]+([PRACTICE,START] if panel.mode=='setup' else [])
                      if panel.mode in ('setup','settings') else [*HISTORY_FILTERS.values(),BACK])
            if mouse is not None and any(rect.collidepoint(mouse) for rect in controls): _sound('button_click')
            action=panel.click_mode(mouse,game)
            if action=='start':
                _start_dealer_run()
            elif action=='exit':
                _exit()
        return True
    practice=panel.mode=='practice'
    deal=panel.practice if practice else game.deal
    if deal is None:
        return False
    if not practice and game.npc_deal_error and not _runtime.run.dealer_dispute:
        line=_dealer_incident('npc_error',game.dealer_index)
        _runtime.run.dealer_dispute=DealerDispute(game.dealer_index,'npc_error',npc_dealer=True,dialogue=line or '')
    before=(panel.mode,panel.feedback,panel.stack_select)
    action=panel.action(event,mouse,deal,
                        ('hybrid' if game.dealing_style!='realistic' else 'realistic') if practice else game.hand_dealing_style,
                        None if practice else _runtime.run.dealer_dispute)
    if not action:
        if before!=(panel.mode,panel.feedback,panel.stack_select) and event.type==pygame.MOUSEBUTTONDOWN:
            _sound('button_click')
        return True
    kind,value=action
    if event.type==pygame.MOUSEBUTTONDOWN and kind!='place': _sound('button_click')
    if kind=='back':
        panel.reset_input()
        if practice:
            panel.mode='setup'
            panel.practice=None
        else:
            _exit()
        return True
    if kind=='resolve':
        _dealer_resolve(value)
        return True
    if kind=='repair':
        busted_deal=deal.complete and not deal.valid
        if busted_deal:
            deal.correct()
        else:
            deal.redeal()
        panel.note='Stage corrected.' if deal.complete else 'Staged cards returned to the deck.'
        if not practice:
            _runtime.run.dealer_social.log(game.hand_number,'repair',0)
            if busted_deal:
                _log('Saloon','Deal corrected. The dealer chip passes to the next live seat next hand.',urgent=True)
    elif kind=='place':
        violations=len(deal.violations)
        if deal.place(value) is not None:
            panel.record_move(value)
            _sound('card_draw')
            if len(deal.violations)>violations:
                if practice:
                    panel.note='Incorrect placement.' if panel.feedback else ''
                else:
                    _dealer_notice(deal.violations[-1])
    elif kind=='trick' and value=='expose' and not practice:
        if deal.expose():
            _dealer_notice('exposed_card')
    elif not practice and kind in ('trick','stack'):
        trick='stack' if kind=='stack' else value
        if deal.cheat(trick,target=value if kind=='stack' else None):
            seat=_runtime.run.dealer_social.notice(_runtime.run.table,_runtime.run.reputation,_runtime.run.dealer_rng,cheating=True,trick=trick)
            if seat is not None:
                issue='caught_'+trick
                _runtime.run.dealer_social.penalize(_runtime.run.table,_runtime.run.reputation,seat,cheating=True)
                line=_dealer_incident(issue,seat)
                _runtime.run.dealer_dispute=DealerDispute(seat,issue,cheating=True,dialogue=line or '')
            else:
                _runtime.run.dealer_social.log(game.hand_number,trick,0)
                panel.note='Trick completed.'
    if practice:
        if deal.valid:
            panel.advance_practice()
        elif deal.complete:
            panel.note='Invalid distribution. Correct or reset the stage.'
    else:
        _dealer_try_commit()
        _check_blunder_thresholds()
    return True


def _draw_dealer_panel(surface,mouse):
    if _runtime.run.dealer_panel.mode=='roster':
        draw_roster(surface,mouse,_runtime.run.roster_selector)
        return
    _runtime.run.dealer_panel.draw(surface,mouse,_runtime.run.game,_dealer_names(),
                          poker_card_fronts(table.game),poker_card_back(table.game),
                          _runtime.run.dealer_social,_runtime.run.dealer_dispute,
                          _runtime.run.dealer_dispute.dialogue if _runtime.run.dealer_dispute else '',
                          roster_mode=_runtime.run.roster_config.get('mode'))


def enter():
    # start() normally creates the run before the router enters this screen.
    if _runtime.run is None:
        start()


def leave():
    if _runtime.run is not None:
        _runtime.run.progression.flush()
    _runtime.run = None
    _reset_ui()


def handle_event(event):
    if _runtime.run is None:
        return
    game = _runtime.run.game
    mouse = state.game_mouse_pos
    if _runtime.run.challenges.pending is not None:
        choice=None
        if event.type==pygame.KEYDOWN:
            choice={pygame.K_1:'apologize',pygame.K_2:'face',pygame.K_RETURN:'face'}.get(event.key)
            if event.key==pygame.K_ESCAPE:
                _exit()
                return
        elif event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
            choice=challenge_choice_at(mouse)
        if choice:
            if event.type==pygame.MOUSEBUTTONDOWN: _sound('button_click')
            _resolve_challenge(choice,pygame.time.get_ticks())
        return
    if _runtime.run.drama.pending is not None:
        choice=None
        if event.type==pygame.KEYDOWN:
            choice={pygame.K_1:'calm',pygame.K_2:'support_source',
                    pygame.K_3:'support_target',pygame.K_4:'neutral',
                    pygame.K_RETURN:'neutral',pygame.K_ESCAPE:'neutral'}.get(event.key)
        elif event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
            choice=choice_at(mouse)
        if choice:
            if event.type==pygame.MOUSEBUTTONDOWN: _sound('button_click')
            _resolve_drama(choice,pygame.time.get_ticks())
        return
    if _runtime.run.pending_draw is not None:
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_ESCAPE, pygame.K_n):
                _runtime.run.pending_draw = None
            elif event.key in (pygame.K_RETURN, pygame.K_y):
                _begin_duel(_runtime.run.pending_draw, 'player')
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if DRAW_CONFIRM_RECT.collidepoint(mouse):
                _sound('button_click')
                _begin_duel(_runtime.run.pending_draw, 'player')
            elif DRAW_CANCEL_RECT.collidepoint(mouse):
                _sound('button_click')
                _runtime.run.pending_draw = None
        return
    if _runtime.run.duel is not None:
        if _runtime.run.duel.phase == 'aim' and (
            (event.type == pygame.KEYDOWN and event.key in (pygame.K_SPACE, pygame.K_RETURN))
            or (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1)
        ):
            _fire_duel()
        return
    if _runtime.run.declaration_pending:
        if event.type == pygame.KEYDOWN and event.key in tuple(getattr(pygame, f'K_{i}') for i in range(1,10)):
            choice = event.key - pygame.K_1
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            choice = get_declaration_at(mouse)
        else:
            return
        if choice is not None:
            if event.type==pygame.MOUSEBUTTONDOWN: _sound('button_click')
            correct, message = declare_hand(_runtime.run.table, choice)
            rank=HAND_RANKS[choice]
            _log('You',dialogue_message('saloon_events','declaration','[DECLARATION - PLACEHOLDER]',rank=rank),urgent=not correct)
            _log('Outlaws',dialogue_message('saloon_events','declaration_correct' if correct else 'declaration_wrong','[DECLARATION RESPONSE - PLACEHOLDER]',rank=rank),urgent=not correct)
            if not correct:
                _log('Saloon', message,urgent=True)
                _announce(message, 3900)
                _sound('poker_check')
                _runtime.run.table.controller.journal.record(game.hand_number,'blunder',message)
                _check_blunder_thresholds()
            _runtime.run.declaration_pending = False
            _runtime.run.street_at = 0
            _runtime.run.game.advance_after_betting_round()
        return
    if _runtime.run.dead or _runtime.run.victory:
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                _exit()
            elif event.key in (pygame.K_n, pygame.K_RETURN):
                _next_hand()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if holdem_exit_rect.collidepoint(mouse):
                _exit()
            elif DEATH_NEW_RUN_RECT.collidepoint(mouse) or holdem_next_hand_rect.collidepoint(mouse):
                _next_hand()
        return
    if (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and mouse is not None
            and _runtime.run.started and not (_runtime.run.dealer_panel.mode or _runtime.run.chat_open or game.recap_open or state.holdem_options_open)):
        if SETTINGS.collidepoint(mouse):
            _sound('button_click')
            _runtime.run.dealer_panel.reset_input()
            _runtime.run.dealer_panel.description_offset=0
            _runtime.run.dealer_panel.mode='settings'
            return
        if INCIDENTS.collidepoint(mouse):
            _sound('button_click')
            _runtime.run.dealer_panel.reset_input()
            _runtime.run.dealer_panel.log_offset=0
            _runtime.run.dealer_panel.mode='log'
            return
    if _dealer_event(event,mouse):
        return
    if event.type == pygame.KEYDOWN:
        if event.key==pygame.K_F8 and not (game.recap_open or state.holdem_options_open or state.holdem_manual_bet_active):
            run=_runtime.run
            run.chat_open=not (run.chat_open and run.chat_mode=='debug')
            run.chat_mode='debug' if run.chat_open else 'direct'
            stop_holdem_bet_slider_drag()
            return
        if _runtime.run.chat_open and event.key!=pygame.K_ESCAPE:
            return
        if state.holdem_manual_bet_active and handle_holdem_manual_bet_key(event, game):
            return
        if event.key == pygame.K_ESCAPE:
            if _runtime.run.chat_open:
                if _runtime.run.chat_mode=='songs': _runtime.run.chat_mode='table'
                else: _runtime.run.chat_open = False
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
        if event.key in commands and not _runtime.run.chat_open:
            _act(commands[event.key])
            return
    if event.type == pygame.MOUSEMOTION:
        if not _runtime.run.chat_open:
            drag_holdem_bet_slider(mouse)
        return
    if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
        stop_holdem_bet_slider_drag()
        return
    if event.type == pygame.MOUSEWHEEL and not _runtime.run.chat_open and mouse and WW_FEED_RECT.collidepoint(mouse):
        if not game.recap_open and not state.holdem_options_open:
            scroll_wild_west_feed(_runtime.run, holdem_log_history, holdem_chat_history, event.y)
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
    if _runtime.run.chat_open:
        if not CHAT_PANEL.collidepoint(mouse):
            _runtime.run.chat_open = False
            return
        kind, value = get_chat_at(mouse, _runtime.run.target_index, _runtime.run.chat_mode)
        if kind == 'close':
            _sound('button_click')
            _runtime.run.chat_open = False
        elif kind=='tab':
            _sound('button_click')
            _runtime.run.chat_mode=value
        elif kind in ('table_action','song'):
            run=_runtime.run
            action='whistle' if kind=='song' else value
            song=value if kind=='song' else None
            if action=="hypnotize":
                if can_speak(game.hand_number,run.dialog_hand,run.dialog_count) and run.progression.hypnotize(run.table):
                    _sound("button_click")
                    run.dialog_hand=game.hand_number
                    run.dialog_count+=1
                    _announce("Hypnotize consumed for this run.")
                    run.chat_open=False
            elif table_available(run.table,action,can_speak(game.hand_number,run.dialog_hand,run.dialog_count),run.reputation,song):
                _sound('button_click')
                if action=='whistle' and song is None:
                    run.chat_mode='songs'
                else:
                    _table_talk(action,song)
        elif kind == 'target':
            if value < len(game.npcs) and not game.npc_busted[value] and _runtime.run.table.controller.social.participants[_runtime.run.table.controller.npc_ids[value]].alive:
                _runtime.run.target_index, _runtime.run.subject_index = fresh_targets(game.npc_busted,value,_runtime.run.subject_index)
                _sound('button_click')
        elif kind == 'subject':
            if value < len(game.npcs) and not game.npc_busted[value] and _runtime.run.table.controller.social.participants[_runtime.run.table.controller.npc_ids[value]].alive and value != _runtime.run.target_index:
                _runtime.run.subject_index = value
                _sound('button_click')
        elif kind == 'action':
            run=_runtime.run
            if action_available(run.table,value,run.target_index,run.subject_index,
                                can_speak(game.hand_number,run.dialog_hand,run.dialog_count),run.reputation):
                _sound('button_click')
                _talk(value)
        elif kind == 'reload':
            _talk('reload')
        return
    feed_tab = get_feed_tab_at(mouse)
    if feed_tab in ("log","chat"):
        state.holdem_active_tab = feed_tab
        if feed_tab=="chat": state.holdem_chat_unread=False
        _sound("button_click")
        return
    if feed_tab=="quick":
        _runtime.run.chat_open = not _runtime.run.chat_open
        _runtime.run.chat_mode='direct'
        stop_holdem_bet_slider_drag()
        _runtime.run.target_index, _runtime.run.subject_index=fresh_targets(game.npc_busted,_runtime.run.target_index,_runtime.run.subject_index)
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
    if update_holdem_bet_slider(mouse, game):
        _sound('button_click')
        return
    action = get_action_at(mouse)
    if action:
        if action == 'raise':
            action = 'raise' if game.current_bet else 'bet'
        if action!='fold': _sound('button_click')
        _act(action)


def late_update():
    if _runtime.run is None:
        return
    game = _runtime.run.game
    now = pygame.time.get_ticks()
    run=_runtime.run
    # Commit XP independently of presentation/modal timing. The original
    # settlement side effects still run at their established call site.
    if run.started and not run.dead and not run.duel and game.hand_complete:
        if 0 in game.winner_indexes:
            run.progression.award("hand",game.hand_number)
        if not game.player_busted and game.all_npcs_busted():
            run.progression.award("victory")
    run.progression.retry_pending()
    if run.progression.pending and not run.progression.warning_shown:
        run.progression.warning_shown=True
        _announce("Wild West XP save failed; retrying. Check your progression file.",6000)
    elif not run.progression.pending:
        run.progression.warning_shown=False
    _check_blunder_thresholds()
    live={identity for identity,busted in zip(run.table.controller.npc_ids,game.npc_busted)
          if not busted and run.table.controller.social.participants[identity].alive}
    feed=run.dialogue_feed
    if run.dead or run.victory or game.player_busted or game.all_npcs_busted():
        feed.archive()
    else:
        feed.archive(lambda item:item.identity is not None and item.identity not in live)
        # During short modal interactions, avoid showing casual speech behind them.
        if not (run.duel or run.challenges.pending or run.drama.pending or run.dealer_panel.mode or
                run.dealer_dispute or run.chat_open or game.recap_open or state.holdem_options_open or game.deal):
            feed.pump(now,_publish_chat)
    if _runtime.run.challenges.pending is not None:
        if _runtime.run.challenges.pending.timed_out(now):
            _resolve_challenge('face',now)
        return
    if _runtime.run.drama.pending is not None:
        if now>=_runtime.run.drama_deadline:
            _resolve_drama('neutral',now)
        return
    if now<_runtime.run.drama_result_until:
        return
    if _runtime.run.duel is not None:
        if _runtime.run.duel.timed_out(now):
            _fire_duel_timeout()
        if _runtime.run.duel is not None and _runtime.run.duel.result_ready(now):
            _resolve_duel()
        return
    if _runtime.run.dead or _runtime.run.victory or _runtime.run.declaration_pending or _runtime.run.pending_draw is not None:
        return
    if _runtime.run.chat_open:
        _runtime.run.npc_at=_runtime.run.street_at=_runtime.run.next_hand_at=0
        return
    if not _runtime.run.started or _runtime.run.dealer_panel.mode or game.deal is not None:
        if game.npc_deal_error and _runtime.run.dealer_dispute is None:
            line=_dealer_incident('npc_error',game.dealer_index)
            _runtime.run.dealer_dispute=DealerDispute(game.dealer_index,'npc_error',npc_dealer=True,dialogue=line or '')
        return
    if _runtime.run.win_sound_at and now >= _runtime.run.win_sound_at:
        _runtime.run.win_sound_at = 0
        _sound('poker_hand_win')
    _report_settlement()
    # NPCs can challenge the player when repeated blunders have pushed them
    # beyond their personal distrust threshold. One confrontation per hand.
    if (not game.hand_complete and game.hand_number > _runtime.run.last_draw_hand
            and game.hand_number > _runtime.run.challenges.last_hand
            and not game.recap_open and not state.holdem_options_open
            and not state.holdem_manual_bet_active
            and _runtime.run.reputation.can_confront(game.hand_number)):
        for idx, npc_id in enumerate(_runtime.run.table.controller.npc_ids):
            if not game.npc_busted[idx] and should_npc_draw(_runtime.run.table, npc_id,
                                                             game.hand_number, _runtime.run.last_draw_hand, _runtime.run.reputation.notoriety):
                if _open_challenge(idx, now):
                    return
    if game.hand_complete:
        _runtime.run.npc_at = _runtime.run.street_at = 0
        if game.recap_open or state.holdem_options_open:
            _runtime.run.next_hand_at=0
            return
        if _advance_drama(now):
            return
        if (not game.player_busted and not game.all_npcs_busted() and
                is_holdem_auto_deal_enabled() and not game.recap_open
                and not _runtime.run.chat_open):
            if not _runtime.run.next_hand_at:
                _runtime.run.next_hand_at = now + get_holdem_next_hand_delay()
            elif now >= _runtime.run.next_hand_at:
                _next_hand()
        else:
            _runtime.run.next_hand_at = 0
        return
    _runtime.run.next_hand_at = 0
    repair_betting_turn(game)
    if game.is_betting_round_complete():
        _runtime.run.npc_at = 0
        if not _runtime.run.street_at:
            _runtime.run.street_at = now + get_holdem_street_delay()
            game.current_actor = -1
        elif now >= _runtime.run.street_at:
            _runtime.run.street_at = 0
            before = game.current_stage
            if before == 'river' and not game.player_folded and 0 in game.get_active_player_indexes() and len(game.get_active_player_indexes()) > 1:
                _runtime.run.declaration_pending = True
                _announce(dialogue_message('status_notices','declaration_required','Declare your hand to finish the showdown.'), 2900)
                return
            if game.advance_after_betting_round() and game.current_stage != before:
                if game.current_stage in ('flop', 'turn', 'river'):
                    _sound('card_draw')
                    _maybe_ambient(now)
        return
    _runtime.run.street_at = 0
    if game.current_actor > 0:
        if not _runtime.run.npc_at:
            _runtime.run.npc_at = now + get_holdem_npc_delay()
        elif now >= _runtime.run.npc_at:
            _runtime.run.npc_at = 0
            idx = game.current_actor - 1
            _refresh_outlaw_ai()
            if game.run_next_npc_action():
                text = (game.npc_action_texts[idx] if idx < len(game.npc_action_texts) else '').lower()
                if text.startswith('checked'):
                    _sound('poker_check')
                elif text.startswith(('called', 'bet', 'raised')):
                    _chips()
                _maybe_ambient(now)
    else:
        _runtime.run.npc_at = 0


def draw():
    if _runtime.run is None:
        return
    g = _runtime.run.game
    surface = window.game_surface
    mouse = state.mouse_pos
    if not _runtime.run.started:
        surface.fill((24,32,36))
        _draw_dealer_panel(surface,mouse)
        return
    seconds = None
    if g.hand_complete and _runtime.run.next_hand_at > 0:
        seconds = max(0, (_runtime.run.next_hand_at - pygame.time.get_ticks() + 999) // 1000)
    draw_texas_holdem(
        surface, mouse, g,
        poker_card_fronts(table.game), poker_card_back(table.game),
        panels.draw_submenu_background, panels.draw_submenu_title,
        buttons.draw_menu_button, portraits.draw_npc_portrait,
        fonts.options_title_font, fonts.option_label_font,
        fonts.difficulty_detail_font, state.player_name,
        table.game.felt_surface, next_hand_seconds=seconds,
        wild_west_panel=lambda surf,pos: draw_wild_west_feed(surf,pos,_runtime.run,
            holdem_log_history,holdem_chat_history,locked=(g.deal is not None)),
    )
    # Cover the disabled standard EXIT button with a real free-exit control.
    draw_modern_button(surface, holdem_exit_rect, 'EXIT', mouse,
                       get_holdem_fonts()['small'], enabled=True)
    if not g.recap_open and not is_holdem_options_open():
        if g.deal is None and not g.hand_complete:
            draw_burn_pile(surface,poker_card_back(table.game),len(g.burn_cards))
        active_status = _runtime.run.status if pygame.time.get_ticks() < _runtime.run.status_until else ''
        draw_status(surface, _runtime.run.table, active_status, mouse, reputation=_runtime.run.reputation)
        if g.deal is None and not g.hand_complete and not _runtime.run.dead and not _runtime.run.victory:
            draw_betting_row(surface, g, mouse)
        elif _runtime.run.dead or _runtime.run.victory or g.player_busted or g.all_npcs_busted():
            draw_modern_button(surface, holdem_next_hand_rect, 'RETURN TO CAREER' if _runtime.run.career_event else 'NEW RUN', mouse,
                               get_holdem_fonts()['small'], enabled=True,
                               accent_color=(155, 100, 46))
        if not (_runtime.run.dead or _runtime.run.victory):
            nav_enabled=not any((_runtime.run.chat_open,_runtime.run.dealer_panel.mode,
                _runtime.run.duel,_runtime.run.challenges.pending,_runtime.run.drama.pending,
                _runtime.run.pending_draw is not None,_runtime.run.declaration_pending))
            draw_modern_button(surface,SETTINGS,'DEAL SETTINGS',mouse,get_holdem_fonts()['small'],enabled=nav_enabled)
            draw_modern_button(surface,INCIDENTS,'HISTORY',mouse,get_holdem_fonts()['small'],enabled=nav_enabled)
            if mouse and SETTINGS.collidepoint(mouse) and nav_enabled:
                tip='Select a different dealing mechanic.'
                font=get_holdem_fonts()['tiny']
                box=pygame.Rect(SETTINGS.right-font.size(tip)[0]-18,SETTINGS.bottom+5,font.size(tip)[0]+18,font.get_linesize()+12)
                draw_translucent_panel(surface,box,(20,25,28,245),border_color=(185,140,73),border_width=1,radius=6)
                surface.blit(font.render(tip,True,(237,224,192)),(box.x+9,box.y+6))
        if g.deal is None and not _runtime.run.chat_open:
            draw_hover_distrust(surface, _runtime.run.table, _runtime.run.social_world, mouse,
                                reputation=_runtime.run.reputation)
        if _runtime.run.chat_open:
            draw_dialogue_menu(surface, _runtime.run.table, mouse, _runtime.run.target_index,
                               can_speak(g.hand_number, _runtime.run.dialog_hand, _runtime.run.dialog_count), _runtime.run.subject_index,
                               _runtime.run.chat_mode, _runtime.run.social_world, _runtime.run.reputation, max(0,3-_runtime.run.dialog_count))
    if (g.deal is not None or _runtime.run.dealer_panel.mode) and not (_runtime.run.dead or _runtime.run.victory or _runtime.run.duel or _runtime.run.pending_draw is not None or _runtime.run.declaration_pending):
        _draw_dealer_panel(surface,mouse)
    if _runtime.run.pending_draw is not None:
        target_index = _runtime.run.pending_draw
        targets, _ = _selected_targets(target_index, 'player')
        draw_draw_warning(surface, mouse,
            _runtime.run.game.npcs[target_index].get('name', 'Outlaw'),
            [_runtime.run.game.npcs[i].get('name', 'Outlaw') for i in targets],
            rounds=_runtime.run.reputation.rounds, warning_lines=_runtime.run.draw_warning_lines)
    if _runtime.run.declaration_pending:
        draw_declaration_panel(surface, mouse)
    if _runtime.run.dead or _runtime.run.victory:
        draw_death_overlay(surface, mouse, dead=_runtime.run.dead,career=_runtime.run.career_event is not None)
    if _runtime.run.drama.pending is not None:
        event=_runtime.run.drama.pending
        seconds=max(0,(_runtime.run.drama_deadline-pygame.time.get_ticks()+999)//1000)
        draw_standoff(surface,mouse,_runtime.run.drama.name(_runtime.run.table,event.source),
                      _runtime.run.drama.name(_runtime.run.table,event.target),seconds)
    if _runtime.run.challenges.pending is not None:
        warning=_runtime.run.challenges.pending
        draw_challenge(surface,mouse,warning,g.npcs[warning.target_index]['name'],pygame.time.get_ticks())
    if _runtime.run.duel is not None:
        _runtime.run.duel.draw(surface, pygame.time.get_ticks(), get_holdem_fonts()['title'])
