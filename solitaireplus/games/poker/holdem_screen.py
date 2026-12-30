"""Texas Hold'em table and buy-in screens, sessions, showdowns and timed NPC turns (moved out of legacy.py)."""
from solitaireplus.career import correspondence
from solitaireplus.games.poker.card_art import poker_card_fronts, poker_card_back
from solitaireplus.games.poker.holdem_ui import ACTION_BET_RAISE as HOLDEM_ACTION_BET_RAISE
from solitaireplus.games.poker.holdem_ui import ACTION_CHECK_CALL as HOLDEM_ACTION_CHECK_CALL
from solitaireplus.games.poker.holdem_ui import ACTION_FOLD as HOLDEM_ACTION_FOLD
from solitaireplus.games.poker.holdem_ui import ACTION_NEXT_HAND as HOLDEM_ACTION_NEXT_HAND
from solitaireplus.games.poker.holdem_ui import ACTION_RETURN as HOLDEM_ACTION_RETURN
from solitaireplus.games.poker.holdem_ui import HOLDEM_LOG_RECT
from solitaireplus.games.poker.holdem import TexasHoldemGame
from solitaireplus.games.poker.holdem_ui_options import career_holdem_setup
from solitaireplus.games.poker.holdem_ui import add_holdem_chat_message
from solitaireplus.career import career_rewards
from solitaireplus.career import career_saving
from solitaireplus.games.poker.holdem_ui import clear_holdem_manual_bet
from solitaireplus.games.poker.holdem_ui import drag_holdem_bet_slider
from solitaireplus.games.poker.holdem_ui import draw_texas_holdem
from solitaireplus.games.poker.holdem_ui import draw_texas_holdem_buy_in
from solitaireplus.games.poker import npc_banter, holdem_chat, holdem_ui_log
from solitaireplus.games.poker.holdem_chat import generate_npc_action_chat
from solitaireplus.games.poker.holdem_chat import generate_player_action_reaction
from solitaireplus.games.poker.holdem_chat import generate_showdown_chat
from solitaireplus.games.poker.holdem_ui import get_holdem_bet_amount
from solitaireplus.games.poker.holdem_ui import get_holdem_log_rows
from solitaireplus.games.poker.holdem_ui import get_holdem_next_hand_delay
from solitaireplus.games.poker.holdem_ui import get_holdem_npc_delay
from solitaireplus.games.poker.holdem_ui import get_holdem_street_delay
from solitaireplus.npc.manager import get_random_npc
from solitaireplus.npc import manager as npc_manager
from solitaireplus.games.poker.holdem_ui import get_texas_holdem_action
from solitaireplus.games.poker.holdem_ui import get_texas_holdem_buy_in_action
from solitaireplus.games.poker.holdem_ui import handle_holdem_manual_bet_click
from solitaireplus.games.poker.holdem_ui import handle_holdem_manual_bet_key
from solitaireplus.games.poker.holdem_ui import handle_holdem_options_click
from solitaireplus.games.poker.holdem_ui import handle_holdem_panel_click
from solitaireplus.games.poker.recap import handle_recap_action
from solitaireplus.games.poker.recap import player_hand_net
from solitaireplus.games.poker.holdem_ui import holdem_log_history
from solitaireplus.games.poker.holdem_ui import is_holdem_auto_deal_enabled
from solitaireplus.games.poker.holdem_ui import is_holdem_options_open
from solitaireplus.games.poker.holdem_ui import reset_texas_holdem_ui_session
from solitaireplus.games.poker.table_timers import reset_table_session
from solitaireplus.games.poker.table_timers import reset_table_timers
import pygame
import random
from solitaireplus.career.rating_events import record_poker_showdown
from solitaireplus.career import poker_playoffs
from solitaireplus.games.poker import career_holdem_preferences
from solitaireplus.games.poker.holdem_ui import scroll_holdem_log
from solitaireplus.app import state
from solitaireplus.app import state_names
from solitaireplus.games.poker.holdem_ui import stop_holdem_bet_slider_drag
from solitaireplus.games.poker.holdem_ui import toggle_holdem_options
from solitaireplus.career.session_summary import track_night_cash
from solitaireplus.games.poker.holdem_ui import update_holdem_bet_slider
from solitaireplus.app.lazy import lazy
table_stakes = lazy("solitaireplus.games.poker.table_stakes")
free_play_select = lazy("solitaireplus.menus.free_play_select")
game_globals = lazy("solitaireplus.app.game_globals")
game_portraits = lazy("solitaireplus.npc.game_portraits")
table = lazy("solitaireplus.games.solitaire.table")
window = lazy("solitaireplus.app.window")
sounds = lazy("solitaireplus.app.sounds")
panels = lazy("solitaireplus.ui.panels")
leveling = lazy("solitaireplus.profile.leveling")
fonts = lazy("solitaireplus.app.fonts")
buttons = lazy("solitaireplus.ui.buttons")


news_screen = lazy("solitaireplus.career.news_screen")
calendar = lazy("solitaireplus.career.calendar")
hub_screen = lazy("solitaireplus.career.hub_screen")

texas_holdem_game = TexasHoldemGame()

TEXAS_HOLDEM_SESSION_END_DELAY = 5000

TEXAS_HOLDEM_TABLE_SWEEP_RATING_BONUS = 100


def _holdem_player_pot_shares(game):
    """The human's chips from each of the last hand's pots, one entry per pot it won.

    Refunds (uncalled chips, a fold win's included) are not pots, so they are
    never counted.
    """
    shares = []
    for award in getattr(game, "last_pot_awards", []):
        if "payouts" in award:
            if 0 in award["payouts"]:
                shares.append(int(award["payouts"][0]))
            continue
        # A record without per-seat payouts: the old share and remainder rule.
        winners = list(award.get("winners", []))
        if 0 not in winners or not winners:
            continue
        ordered = sorted(winners)
        share = int(award.get("share", 0) or 0)
        remainder = int(award.get("remainder", 0) or 0)
        player_share = share
        if ordered.index(0) < remainder:
            player_share += 1
        shares.append(player_share)
    return shares


def get_holdem_player_winnings(game=None):
    """Chips the human won from the last hand's pots (refunds are not winnings).

    game: the Hold'em, Draw or Stud engine (default: this screen's Hold'em game).
    A fold win is settled like a showdown: the winner's own uncalled chips are
    a refund, not winnings. The Hold'em win achievement adds it to
    holdem_total_winnings; cash-win fans use the net (recap.player_hand_net).
    """
    if game is None:
        game = texas_holdem_game
    return sum(_holdem_player_pot_shares(game))


def get_holdem_player_largest_pot(game=None):
    """The human's share of the largest single pot it won in the last hand.

    Refunds are excluded, as in get_holdem_player_winnings. The 'single pot'
    achievement flags (holdem_1000_win, holdem_25000_win) read it, so side
    pots won in one hand are never added together for them.
    """
    if game is None:
        game = texas_holdem_game
    return max(_holdem_player_pot_shares(game), default=0)


def post_texas_holdem_chat(
        chat_entry, trigger=None
):

    if not chat_entry:
        return

    speaker, message = (
        chat_entry
    )

    add_holdem_chat_message(
        speaker,
        message
    )
    if trigger and state.holdem_table_chat_enabled:
        game = texas_holdem_game
        banter = getattr(game, "table_banter", None)
        if banter is not None:
            reply = banter.reply(game, speaker, trigger, pygame.time.get_ticks(),
                                 get_holdem_npc_delay())
            if reply:
                holdem_ui_log._queue_holdem_quick_chat_responses([reply])

def process_texas_holdem_showdown():

    # ==================================================
    # Only process completed showdowns
    # ==================================================

    if not texas_holdem_game.hand_complete:
        return

    if (
            texas_holdem_game.current_stage
            != "showdown"
    ):
        return

    # ==================================================
    # Don't process the same showdown every frame
    # ==================================================

    if (
            texas_holdem_game.hand_number
            == state.texas_holdem_last_processed_showdown_hand
    ):
        return

    state.texas_holdem_last_processed_showdown_hand = (
        texas_holdem_game.hand_number
    )
    duel = getattr(texas_holdem_game, "duel_id", None) is not None
    if not duel: record_poker_showdown(texas_holdem_game)
    if getattr(texas_holdem_game, "playoff_period", None) is not None:
        poker_playoffs.remember_eliminations(texas_holdem_game)
        hands, chips, opponents = poker_playoffs.settled_stacks(texas_holdem_game)
        if poker_playoffs.evaluate_attempt(hands, chips, opponents, round_number=texas_holdem_game.playoff_round,
                bust_rank=poker_playoffs.bust_rank_for_game(texas_holdem_game, chips, opponents)) is not None:
            state.texas_holdem_next_hand_at = 0
            state.texas_holdem_session_end_at = pygame.time.get_ticks() + TEXAS_HOLDEM_SESSION_END_DELAY
            texas_holdem_game.result_text += " PLAYOFFS COMPLETE — Return to settle."
            return

    # ==================================================
    # SHOWDOWN AUDIO
    # ==================================================

    sounds.audio.play_sound(
        "card_flip"
    )

    # Player won at least one pot.
    if 0 in texas_holdem_game.winner_indexes:
        state.texas_holdem_hand_win_sound_at = (
                pygame.time.get_ticks()
                + 450
        )
        # Fans on what the human made on the hand (its net), as every casino
        # game pays them: its own chips back (an uncalled shove, a refund)
        # earn none, and a hand that won a pot but lost money pays nothing.
        net_win = player_hand_net(texas_holdem_game)
        if net_win > 0 and not duel:
            career_rewards.award_fans_for_cash_win(
                net_win,
                "Hold'em hand win"
            )

        holdem_result = texas_holdem_game.get_showdown_result(0)
        holdem_score = holdem_result[0] if holdem_result else None
        if not duel:
            leveling.process_achievement_event(
                "holdem_hand_win",
                winnings=get_holdem_player_winnings(),
                largest_pot=get_holdem_player_largest_pot(),
                category=(holdem_score[0] if holdem_score else None),
                high=(holdem_score[1] if holdem_score and len(holdem_score) > 1 else None),
            )

    # ==================================================
    # NPC showdown / knockout chat
    # ==================================================

    showdown_messages = (
        generate_showdown_chat(
            texas_holdem_game
        )
    )

    for chat_entry in showdown_messages:

        busted_names = {texas_holdem_game.get_table_player_name(seat)
                        for seat in texas_holdem_game.last_hand_busted_indexes if seat > 0}
        post_texas_holdem_chat(
            chat_entry, trigger="bust" if chat_entry[0] in busted_names else "showdown"
        )

    # ==================================================
    # PLAYER BUSTED
    # ==================================================

    if texas_holdem_game.player_busted:

        state.texas_holdem_next_hand_at = 0

        texas_holdem_game.result_text += (
            " You are out of chips."
        )

        state.texas_holdem_session_end_at = (
            pygame.time.get_ticks()
            + TEXAS_HOLDEM_SESSION_END_DELAY
        )

        return

    # ==================================================
    # PLAYER CLEARED THE TABLE
    # ==================================================

    if texas_holdem_game.all_npcs_busted():

        state.texas_holdem_next_hand_at = 0

        fan_gain = 0

        if not duel and not state.texas_holdem_table_sweep_rewarded:
            leveling.process_achievement_event("poker_table_clear", game="texas_holdem")
            if not duel and state.current_game_mode == "career":
                fan_gain = career_rewards.award_fans_for_rating_win(
                    TEXAS_HOLDEM_TABLE_SWEEP_RATING_BONUS,
                    "Hold'em table clear"
                )
                state.career_event_has_activity = True
            state.texas_holdem_table_sweep_rewarded = True

        texas_holdem_game.result_text += " TABLE CLEARED!"
        if not duel and state.current_game_mode == "career":
            texas_holdem_game.result_text += (
                " Rating settles on cash-out. "
                f"+{fan_gain:,} Fans."
            )

        state.texas_holdem_session_end_at = (
            pygame.time.get_ticks()
            + TEXAS_HOLDEM_SESSION_END_DELAY
        )

# ==================================================
# TEXAS HOLD'EM AUDIO HELPERS
# ==================================================

def play_texas_holdem_chip_sound():

    sound_name = random.choice(
        (
            "poker_chips_1",
            "poker_chips_2",
            "poker_chips_3",
        )
    )

    sounds.audio.play_sound(
        sound_name
    )


def play_texas_holdem_npc_action_sound(
        npc_index
):

    if not (
            0
            <= npc_index
            < len(
                texas_holdem_game.npc_action_texts
            )
    ):
        return

    action_text = (
        texas_holdem_game
        .npc_action_texts[
            npc_index
        ]
        .strip()
        .lower()
    )

    # Check
    if action_text.startswith(
            "checked"
    ):

        sounds.audio.play_sound(
            "poker_check"
        )

        return

    # Bet / Call / Raise
    if action_text.startswith(
            (
                "called",
                "bet",
                "raised",
            )
    ):

        play_texas_holdem_chip_sound()


def play_texas_holdem_new_hand_sound():

    sounds.audio.play_sound(
        "card_draw"
    )


def play_texas_holdem_street_sound():

    sounds.audio.play_sound(
        "card_draw"
    )


# ==================================================
# SCHEDULE NEXT NPC ACTION
# ==================================================

def schedule_texas_holdem_npc_action():

    if (
            not texas_holdem_game.hand_complete
            and not texas_holdem_game.betting_round_complete
            and texas_holdem_game.current_actor != 0
    ):
        state.texas_holdem_next_npc_action_at = (
                pygame.time.get_ticks()
                + get_holdem_npc_delay()
        )

def get_texas_holdem_opponents():

    opponents = []
    used_ids = []

    while len(opponents) < 4:

        npc = get_random_npc(
            exclude_ids=used_ids
        )

        if npc is None:
            break

        opponents.append(
            npc
        )

        used_ids.append(
            npc["id"]
        )

    return opponents

def start_poker_playoffs():
    """Enter today's tournament, consuming the event before any hands are dealt."""
    entry = state.career_event_entry
    if not isinstance(entry, dict) or entry.get("event_id") != "poker_playoffs":
        return False
    period = poker_playoffs.event_period(state.career_year, state.career_month)
    if state.career_month % 2 == 0 or not poker_playoffs.can_enter(state.career_poker_playoffs, period):
        return False
    round_number = poker_playoffs.normalize_progress(state.career_poker_playoffs)["round"]
    opponents = poker_playoffs.round_opponents(round_number, npc_manager.NPCS, npc_manager.BASE_NPCS, state.career_poker_playoffs)
    if len(opponents) < 4:
        return False
    previous = state.career_poker_playoffs
    state.career_poker_playoffs = poker_playoffs.begin_attempt(previous, period)
    state.career_poker_playoffs['season_roster'] = poker_playoffs.season_roster(previous, npc_manager.NPCS, npc_manager.BASE_NPCS)
    poker_playoffs.record_retry_field(state.career_poker_playoffs, round_number, opponents, [])
    state.current_game_mode = "career"
    # Save the consumed entry before dealing. An interrupted session cannot be replayed.
    try:
        saved = career_saving.auto_save_career()
    except OSError:
        state.career_poker_playoffs = previous
        return False
    if not saved and not state.guest_mode:
        state.career_poker_playoffs = previous
        return False
    chips, small, _big = poker_playoffs.round_stakes(round_number)
    return start_texas_holdem_session(chips, opponents,
                                     (small, 0, 2.0),
                                     playoff_period=period)


def start_debug_poker_playoffs(round_number):
    """Practice a fixed field without consuming a career event or granting rewards."""
    from solitaireplus.debug import game_mode
    if state.texas_holdem_buy_in_active:
        return False
    opponents = poker_playoffs.round_opponents(round_number, npc_manager.NPCS, npc_manager.BASE_NPCS)
    if len(opponents) != 4:
        return False
    chips, small, _big = poker_playoffs.round_stakes(round_number)
    saved_night = game_mode.keep_night_context()
    saved_mode = state.current_game_mode
    state.current_game_mode = "debug"
    try:
        started = start_texas_holdem_session(chips, opponents, (small, 0, 2.0),
            playoff_period=-1, debug_playoff_round=round_number)
    except Exception:
        state.current_game_mode = saved_mode
        game_mode.restore_night_context(saved_night)
        raise
    if not started:
        state.current_game_mode = saved_mode
        game_mode.restore_night_context(saved_night)
        return False
    texas_holdem_game.playoff_debug_context = (saved_mode, saved_night)
    return True


def finish_poker_playoffs():
    game = texas_holdem_game
    if getattr(game, "playoff_debug_context", None) is not None:
        from solitaireplus.debug import game_mode, menu
        saved_mode, saved_night = game.playoff_debug_context
        hands, chips, opponents = poker_playoffs.settled_stacks(game)
        result = poker_playoffs.evaluate_attempt(hands, chips, opponents,
            voluntary=True, round_number=game.playoff_round,
            bust_rank=poker_playoffs.bust_rank_for_game(game, chips, opponents))
        state.texas_holdem_buy_in_active = False
        reset_table_timers("texas_holdem")
        game.playoff_period = None
        game.playoff_debug_context = None
        game.playoff_cashout_confirm = False
        state.current_game_mode = saved_mode
        game_mode.restore_night_context(saved_night)
        state.current_state = state_names.STATE_DEBUG_MENU
        menu.show_debug_message(f"Practice R{game.playoff_round}: {result['outcome'].upper()} | no career rewards", duration=4500)
        return
    if not state.texas_holdem_buy_in_active:
        return
    hands, chips, opponents = poker_playoffs.settled_stacks(game)
    settled = poker_playoffs.finish_attempt(state.career_poker_playoffs,
        game.playoff_period, hands, chips, opponents, voluntary=True,
        bust_rank=poker_playoffs.bust_rank_for_game(game, chips, opponents))
    if settled is None:
        # Never send a comped stack through the normal cash-out path.
        state.texas_holdem_buy_in_active = False
        reset_table_timers("texas_holdem")
        state.current_state = state_names.STATE_CAREER_HUB
        return
    progress, result = settled
    state.texas_holdem_buy_in_active = False
    state.career_poker_playoffs = progress
    correspondence.observe_cash(state)
    state.career_cash += result["profit"] + result["bonus_cash"]
    correspondence.observe_cash(state, "Texas Hold'em")
    state.texas_holdem_session_net = result["profit"]
    actual_fans = career_rewards.award_career_fans(result["bonus_fans"], "Poker Playoffs qualification") if result["bonus_fans"] else 0
    game.playoff_rating_request = result["rating_request"]
    game.playoff_advanced = result["outcome"] == "advanced"
    actual_rating = career_rewards.rate_poker_cash_out("texas_holdem", game)
    state.career_event_has_activity = True
    names = [state.player_name, *(npc.get("name", "Opponent") for npc in game.npcs)]
    rows = poker_playoffs.final_standings(names, [chips, *opponents],
        game.playoff_eliminations, result["round"], result)
    if not result["champion"]:
        poker_playoffs.record_retry_field(progress, result["round"], game.npcs, rows)
    result.update(standings=rows, actual_fans=actual_fans, actual_rating=actual_rating)
    label = "CHAMPION" if result["champion"] else "ADVANCES" if game.playoff_advanced else "ELIMINATED"
    news_screen.add_career_news(f"PLAYOFFS S{result['season']} R{result['round']}: {state.player_name.upper()} {label}",
        poker_playoffs.standings_news(result, rows, actual_fans, actual_rating), "poker")
    career_holdem_preferences.capture()
    reset_table_timers("texas_holdem")
    game.playoff_period = None
    # Finish this calendar day rather than returning to the ordinary Poker Night menu.
    state.current_state = state_names.STATE_CAREER_HUB
    calendar.advance_career_day()
    career_saving.auto_save_career()
    hub_screen.career_hub_controls.playoffs_result = result


def start_texas_holdem_session(
        starting_stack=None,
        opponents=None,
        blind_setup=None,
        playoff_period=None,
        debug_playoff_round=None,
        duel_id=None
):

    # ==================================================
    # Determine / validate buy-in
    # ==================================================

    if starting_stack is None:

        # Debug/direct-entry fallback.
        starting_stack = (
            table_stakes.get_poker_starting_stack()
        )

    starting_stack = int(
        starting_stack
    )

    if playoff_period is None and duel_id is None:
        starting_stack = min(starting_stack, state.career_cash)

    if (
            starting_stack
            < table_stakes.TEXAS_HOLDEM_MIN_BUY_IN
    ):

        print(
            "Not enough cash to enter Poker Night."
        )

        return False

    # ==================================================
    # Ante scales from selected buy-in
    # ==================================================

    ante = (
        table_stakes.get_poker_ante(
            starting_stack,
            high_stakes=False
        )
    )

    # ==================================================
    # Choose opponents
    # ==================================================

    if blind_setup is not None:
        small_blind, interval, multiplier = blind_setup
        if (type(small_blind) is not int or not 1 <= small_blind <= max(100_000_000, ante)
                or type(interval) is not int or interval not in (0, 5, 10, 15)
                or type(multiplier) not in (int, float) or multiplier not in (1.25, 1.5, 2.0)):
            return False
        ante = small_blind

    if opponents is None:
        opponents = get_texas_holdem_opponents()
    else:
        opponents = list(opponents)[:4]

    if len(opponents) < (1 if duel_id is not None else 4):

        print(
            "Could not find the Hold'em duel opponent." if duel_id is not None
            else "Could not find four Hold'em opponents."
        )

        return False

    # ==================================================
    # Career cash -> poker stack
    # ==================================================

    if playoff_period is None and duel_id is None:
        correspondence.observe_cash(state)
        state.career_cash -= starting_stack
        correspondence.observe_cash(state, "Texas Hold'em")

    state.texas_holdem_starting_stack = (
        starting_stack
    )

    state.texas_holdem_session_net = 0

    state.texas_holdem_buy_in_active = duel_id is None
    texas_holdem_game.session_xp_rewarded = False

    # ==================================================
    # Reset runtime timers, the processed-showdown marker
    # and the once-per-session table-clear bonus (as in
    # Draw and Stud), and the last session's chat.
    # ==================================================

    reset_table_session("texas_holdem")
    reset_texas_holdem_ui_session()
    texas_holdem_game.table_banter = npc_banter.TableBanter()

    # ==================================================
    # Start poker session
    # ==================================================

    texas_holdem_game.duel_id = duel_id
    texas_holdem_game.career_session_rated = duel_id is None and state.current_game_mode == "career"
    texas_holdem_game.learning_store = game_globals.game_namespace().get("career_poker_learning") if duel_id is None and state.current_game_mode == "career" else None
    from solitaireplus.games.poker.npc_inputs import career_poker_opponent
    if duel_id is None and playoff_period is None:
        opponents = [career_poker_opponent(state, npc) for npc in opponents]
    texas_holdem_game.start_session(
        opponents,
        starting_stack,
        ante
    )
    texas_holdem_game.playoff_period = playoff_period
    texas_holdem_game.playoff_cashout_confirm = False
    texas_holdem_game.playoff_eliminations = {}
    texas_holdem_game.playoff_rating_request = None
    texas_holdem_game.playoff_advanced = False
    if state.current_game_mode == "career":
        career_holdem_preferences.restore()
    texas_holdem_game.playoff_debug_context = None
    texas_holdem_game.playoff_round = (debug_playoff_round if debug_playoff_round is not None else
        poker_playoffs.normalize_progress(state.career_poker_playoffs)["round"] if playoff_period is not None else 0)
    if playoff_period is not None:
        texas_holdem_game.opening_tempo_hands = poker_playoffs.opening_hands(texas_holdem_game.playoff_round)
    if blind_setup is not None:
        texas_holdem_game.configure_blinds(interval, multiplier)

    if texas_holdem_game.start_hand():

        play_texas_holdem_new_hand_sound()

    state.career_event_has_activity = True

    state.current_state = state_names.STATE_TEXAS_HOLDEM

    return True

def finish_texas_holdem_session():
    if getattr(texas_holdem_game, "duel_id", None) is not None:
        from solitaireplus.games.poker import duel_session
        return duel_session.finish(state, texas_holdem_game, "texas_holdem", reset_table_timers, career_saving.auto_save_career)
    if getattr(texas_holdem_game, "playoff_period", None) is not None:
        return finish_poker_playoffs()

    if state.texas_holdem_buy_in_active:

        correspondence.observe_cash(state)
        state.career_cash += (
            texas_holdem_game.player_stack
        )
        correspondence.observe_cash(state, "Texas Hold'em")

        state.texas_holdem_session_net = (
            texas_holdem_game.player_stack
            - state.texas_holdem_starting_stack
        )

        state.texas_holdem_buy_in_active = False
        track_night_cash(game_globals.game_namespace(), "texas_holdem", state.texas_holdem_session_net)
        record_poker_showdown(texas_holdem_game)
        career_rewards.rate_poker_cash_out("texas_holdem", texas_holdem_game)
        # The surrounding buy-in-active guard is consumed above, so repeated
        # exits cannot count the same cash-out twice. Use actual banked net,
        # not completed-hand rating snapshots or cumulative pot winnings.
        if state.current_game_mode == "career" and not state.guest_mode:
            leveling.process_achievement_event(
                "holdem_career_cash_out", net=state.texas_holdem_session_net)

    if (
            texas_holdem_game.current_stage
            != "ready"
    ):

        state.career_event_has_activity = True

    reset_table_timers("texas_holdem")

    if (
            len(getattr(texas_holdem_game, "rating_seen_hands", ())) > 0
            and not getattr(texas_holdem_game, "session_xp_rewarded", False)
    ):
        won_session = state.texas_holdem_session_net > 0
        leveling.award_game_xp("texas_holdem", won=won_session)
        if state.current_game_mode == "career" and state.texas_holdem_session_net < 0:
            career_rewards.lose_fans_for_bad_result(
                "Rough Hold'em session",
                net_loss=abs(state.texas_holdem_session_net),
            )
        texas_holdem_game.session_xp_rewarded = True

    if state.current_game_mode == "free":
        free_play_select.finish_free_play_sandbox()
        state.current_state = state_names.STATE_FREE_PLAY_SELECT
    else:
        state.current_state = state_names.STATE_CAREER_EVENT_SELECT
        career_saving.auto_save_career()


def loop_enter_texas_holdem_buy_in():
    career_holdem_setup.reset()
    state.holdem_setup_editing = False


def loop_leave_texas_holdem_buy_in():
    career_holdem_setup.blur()
    state.holdem_setup_editing = False


def start_configured_holdem(amount):
    if amount is None or amount > state.career_cash:
        career_holdem_setup.error = "Enter a buy-in within your available cash."
        return False
    values = career_holdem_setup.values(amount, table_stakes.TEXAS_HOLDEM_MIN_BUY_IN)
    if values is None:
        return False
    stack, blind, interval, multiplier = values
    return start_texas_holdem_session(stack, blind_setup=(blind, interval, multiplier))


def loop_event_texas_holdem_buy_in(event):
    """Buy-in and independent blind settings."""
    setup_action = career_holdem_setup.event(event, state.game_mouse_pos, 320, 525)
    state.holdem_setup_editing = career_holdem_setup.focus is not None
    if setup_action == "apply":
        start_configured_holdem(career_holdem_setup.amount(career_holdem_setup.buy_in))
        return
    if setup_action:
        return

    if (
            event.type
            == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and state.game_mouse_pos is not None
    ):

        buy_in_action = (
            get_texas_holdem_buy_in_action(
                state.game_mouse_pos,
                state.career_cash,
                table_stakes.TEXAS_HOLDEM_MIN_BUY_IN
            )
        )

        if buy_in_action is not None:

            action_type, amount = (
                buy_in_action
            )

            # ------------------------------------------
            # Back
            # ------------------------------------------

            if action_type == "back":
                sounds.audio.play_sound(
                    "button_click"
                )

                if state.current_game_mode == "free":
                    free_play_select.finish_free_play_sandbox()
                    state.current_state = state_names.STATE_FREE_PLAY_SELECT
                else:
                    state.current_state = state_names.STATE_CAREER_EVENT_SELECT

            # ------------------------------------------
            # Buy in
            # ------------------------------------------

            elif (
                    action_type
                    == "buy_in"
            ):

                sounds.audio.play_sound(
                    "button_click"
                )

                start_configured_holdem(amount)


def draw_playoff_cashout_confirmation():
    from solitaireplus.ui import text as ui_text
    game = texas_holdem_game
    if not getattr(game, 'playoff_cashout_confirm', False):
        return
    surface = window.game_surface
    shade = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    shade.fill((0, 0, 0, 155))
    surface.blit(shade, (0, 0))
    panel = pygame.Rect(363, 230, 640, 305)
    pygame.draw.rect(surface, (24, 43, 35), panel, border_radius=12)
    pygame.draw.rect(surface, (140, 218, 157), panel, 2, border_radius=12)
    hands, chips, opponents = poker_playoffs.settled_stacks(game)
    cash, fans, gain, loss = poker_playoffs.round_rewards(game.playoff_round)
    rank = 1 + sum(x > chips for x in opponents)
    def line(text, y, size):
        img = ui_text.get_font(['arial', 'dejavusans'], size, sysfont=True).render(text, True, (239, 245, 239))
        surface.blit(img, img.get_rect(center=(683, y)))
    line('CASH OUT AND ADVANCE?', 271, 31)
    line(f'Round {game.playoff_round} | Place {rank} | {hands} hands', 320, 24)
    line('No cash awarded in practice' if getattr(game, 'playoff_debug_context', None) is not None else f'Cash +${cash + max(0, chips-poker_playoffs.round_stakes(game.playoff_round)[0]):,}', 365, 25)
    line('PRACTICE ONLY - no career rewards' if getattr(game, 'playoff_debug_context', None) is not None else f'Fans +{fans:,} | Poker rating +{gain:,}', 400, 24)
    buttons.draw_button(pygame.Rect(405, 450, 265, 48), 'Cash Out', font=fonts.option_label_font)
    buttons.draw_button(pygame.Rect(696, 450, 265, 48), 'Keep Playing', font=fonts.option_label_font)


def handle_playoff_cashout_confirmation(event):
    game = texas_holdem_game
    if not getattr(game, 'playoff_cashout_confirm', False):
        return False
    cancel = event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE
    accept = event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN
    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and state.game_mouse_pos is not None:
        accept = pygame.Rect(405, 450, 265, 48).collidepoint(state.game_mouse_pos)
        cancel = pygame.Rect(696, 450, 265, 48).collidepoint(state.game_mouse_pos)
    if cancel or accept:
        sounds.audio.play_sound('button_click')
        game.playoff_cashout_confirm = False
        if accept and poker_playoffs.can_cash_out(game):
            finish_texas_holdem_session()
    return True


def loop_event_texas_holdem(event):
    if handle_playoff_cashout_confirmation(event):
        return
    """Old main-loop event branch for STATE_TEXAS_HOLDEM."""

    if getattr(texas_holdem_game, "recap_open", False):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            from solitaireplus.games.poker.recap import get_recap_action
            handle_recap_action(texas_holdem_game, get_recap_action(state.game_mouse_pos, texas_holdem_game))
            if not texas_holdem_game.recap_open:
                state.texas_holdem_next_hand_at = 0
                if texas_holdem_game.player_busted or texas_holdem_game.all_npcs_busted():
                    state.texas_holdem_session_end_at = pygame.time.get_ticks() + TEXAS_HOLDEM_SESSION_END_DELAY
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            texas_holdem_game.recap_open = False
            state.texas_holdem_next_hand_at = 0
            if texas_holdem_game.player_busted or texas_holdem_game.all_npcs_busted():
                state.texas_holdem_session_end_at = pygame.time.get_ticks() + TEXAS_HOLDEM_SESSION_END_DELAY
        return

    # ==================================================
    # Keyboard: manual bet / raise-to entry only
    # ==================================================

    if event.type == pygame.KEYDOWN:

        handle_holdem_manual_bet_key(
            event,
            texas_holdem_game
        )

    # ==================================================
    # Game Log scrolling
    # ==================================================

    elif (
            event.type == pygame.MOUSEWHEEL
            and state.game_mouse_pos is not None
            and HOLDEM_LOG_RECT.collidepoint(
        state.game_mouse_pos
    )
    ):

        # The log scrolls by rows: a long line wraps onto several.
        scroll_holdem_log(
            event.y,
            len(get_holdem_log_rows(holdem_log_history))
        )

    # ==================================================
    # Drag bet slider
    # ==================================================

    elif (
            event.type == pygame.MOUSEMOTION
            and state.game_mouse_pos is not None
    ):

        drag_holdem_bet_slider(
            state.game_mouse_pos
        )


    # ==================================================
    # Release bet slider
    # ==================================================

    elif (
            event.type == pygame.MOUSEBUTTONUP
            and event.button == 1
    ):

        stop_holdem_bet_slider_drag()

    # ==================================================
    # Mouse controls
    # ==================================================

    elif (
            event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and state.game_mouse_pos is not None
    ):

        # ==================================================
        # Poker options overlay
        # ==================================================

        if is_holdem_options_open():

            option_changed = (
                handle_holdem_options_click(
                    state.game_mouse_pos
                )
            )

            if option_changed:
                if state.current_game_mode == "career":
                    career_holdem_preferences.capture()
                sounds.audio.play_sound(
                    "button_click"
                )

            # Consume every click while overlay is open.
            return

        # ==================================================
        # Manual bet / raise-to entry
        # ==================================================

        if handle_holdem_manual_bet_click(
                state.game_mouse_pos,
                texas_holdem_game
        ):
            sounds.audio.play_sound("button_click")
            return

        # ==================================================
        # Log / Chat tabs
        # ==================================================

        panel_handled = (
            handle_holdem_panel_click(
                state.game_mouse_pos
            )
        )

        if panel_handled:

            sounds.audio.play_sound(
                "button_click"
            )

        else:

            # ==================================================
            # Bet slider / shortcut buttons
            # ==================================================

            slider_handled = (
                update_holdem_bet_slider(
                    state.game_mouse_pos,
                    texas_holdem_game
                )
            )

            if slider_handled:

                sounds.audio.play_sound(
                    "button_click"
                )

            else:

                # ==================================================
                # Main Hold'em controls
                # ==================================================

                holdem_action = (
                    get_texas_holdem_action(
                        state.game_mouse_pos,
                        texas_holdem_game
                    )
                )

                # ------------------------------------------
                # Next Hand
                # ------------------------------------------

                if handle_recap_action(texas_holdem_game, holdem_action):
                    if holdem_action != "recap_block":
                        sounds.audio.play_sound("button_click")
                    state.texas_holdem_next_hand_at = 0
                    if not texas_holdem_game.recap_open and (texas_holdem_game.player_busted or texas_holdem_game.all_npcs_busted()):
                        state.texas_holdem_session_end_at = pygame.time.get_ticks() + TEXAS_HOLDEM_SESSION_END_DELAY
                elif (
                        holdem_action
                        == HOLDEM_ACTION_NEXT_HAND
                ):

                    if (
                            (texas_holdem_game.all_npcs_busted()
                            or (getattr(texas_holdem_game, "playoff_period", None) is not None
                                and texas_holdem_game.hand_number >= poker_playoffs.hand_limits(texas_holdem_game.playoff_round)[1]))
                            and not texas_holdem_game.player_busted
                    ):
                        sounds.audio.play_sound(
                            "button_click"
                        )

                        process_texas_holdem_showdown()

                        finish_texas_holdem_session()

                    elif (
                            texas_holdem_game.player_stack > 0
                            and not texas_holdem_game.player_busted
                    ):
                        sounds.audio.play_sound(
                            "button_click"
                        )

                        state.texas_holdem_next_hand_at = 0

                        if texas_holdem_game.start_hand():
                            play_texas_holdem_new_hand_sound()

                elif (
                        holdem_action
                        == HOLDEM_ACTION_FOLD
                ):

                    if texas_holdem_game.player_fold():
                        sounds.audio.play_sound(
                            "button_click"
                        )

                        state.texas_holdem_session_net = (
                                texas_holdem_game.player_stack
                                - state.texas_holdem_starting_stack
                        )

                        state.career_event_has_activity = True

                        # With two or more NPCs left the hand goes on:
                        # their turns and the streets run on the usual
                        # NPC and street delays (NEW-3).
                        schedule_texas_holdem_npc_action()

                # ------------------------------------------
                # Check / Call
                # ------------------------------------------

                elif (
                        holdem_action
                        == HOLDEM_ACTION_CHECK_CALL
                ):

                    amount_to_call = (
                        texas_holdem_game
                        .get_player_amount_to_call()
                    )

                    if amount_to_call > 0:

                        state.success = (
                            texas_holdem_game
                            .player_call()
                        )

                    else:

                        state.success = (
                            texas_holdem_game
                            .player_check()
                        )

                    if state.success:

                        if amount_to_call > 0:

                            play_texas_holdem_chip_sound()

                            state.player_chat_action = (
                                "call"
                            )

                        else:

                            sounds.audio.play_sound(
                                "poker_check"
                            )

                            state.player_chat_action = (
                                "check"
                            )

                        post_texas_holdem_chat(
                            generate_player_action_reaction(
                                texas_holdem_game,
                                state.player_chat_action
                            )
                        )

                        schedule_texas_holdem_npc_action()

                # ------------------------------------------
                # Bet / Raise
                # ------------------------------------------

                elif (
                        holdem_action
                        == HOLDEM_ACTION_BET_RAISE
                ):

                    bet_amount = (
                        get_holdem_bet_amount(
                            texas_holdem_game
                        )
                    )

                    if (
                            texas_holdem_game.current_bet
                            == 0
                    ):

                        state.player_chat_action = (
                            "bet"
                        )

                        state.success = (
                            texas_holdem_game
                            .player_bet(
                                bet_amount
                            )
                        )

                    else:

                        state.player_chat_action = (
                            "raise"
                        )

                        state.success = (
                            texas_holdem_game
                            .player_raise(
                                bet_amount
                            )
                        )

                    if state.success:
                        play_texas_holdem_chip_sound()
                        clear_holdem_manual_bet()

                        post_texas_holdem_chat(
                            generate_player_action_reaction(
                                texas_holdem_game,
                                state.player_chat_action
                            )
                        )

                        schedule_texas_holdem_npc_action()

                # ------------------------------------------
                # Exit
                # ------------------------------------------

                elif (
                        holdem_action
                        == HOLDEM_ACTION_RETURN
                ):

                    sounds.audio.play_sound(
                        "button_click"
                    )

                    if poker_playoffs.can_cash_out(texas_holdem_game):
                        texas_holdem_game.playoff_cashout_confirm = True
                    else:
                        finish_texas_holdem_session()

                # ------------------------------------------
                # Options
                # ------------------------------------------

                elif holdem_action == "options":

                    sounds.audio.play_sound(
                        "button_click"
                    )

                    toggle_holdem_options()


def loop_draw_texas_holdem_buy_in():
    """Old draw-chain branch for STATE_TEXAS_HOLDEM_BUY_IN."""

    draw_texas_holdem_buy_in(
        window.game_surface,
        state.game_mouse_pos,
        state.career_cash,
        panels.draw_submenu_background,
        minimum_buy_in=table_stakes.TEXAS_HOLDEM_MIN_BUY_IN
    )


def loop_draw_texas_holdem():
    """Old draw-chain branch for STATE_TEXAS_HOLDEM."""

    texas_holdem_next_hand_seconds = None

    if (
            texas_holdem_game.hand_complete
            and state.texas_holdem_next_hand_at > 0
    ):
        remaining_ms = max(
            0,
            state.texas_holdem_next_hand_at
            - pygame.time.get_ticks()
        )

        texas_holdem_next_hand_seconds = (
            remaining_ms + 999
        ) // 1000

    draw_texas_holdem(
        window.game_surface,
        state.game_mouse_pos,
        texas_holdem_game,
        poker_card_fronts(table.game),
        poker_card_back(table.game),
        panels.draw_submenu_background,
        panels.draw_submenu_title,
        buttons.draw_menu_button,
        game_portraits.draw_npc_portrait,
        fonts.options_title_font,
        fonts.option_label_font,
        fonts.difficulty_detail_font,
        state.player_name,
        table.game.felt_surface,
        next_hand_seconds=(
            texas_holdem_next_hand_seconds
        )
    )

    draw_playoff_cashout_confirmation()


def loop_late_texas_holdem():
    if getattr(texas_holdem_game, "playoff_cashout_confirm", False):
        return
    """Old timed-NPC branch for STATE_TEXAS_HOLDEM (runs after drawing, as before)."""

    now = pygame.time.get_ticks()
    from solitaireplus.games.poker.turn_flow import repair_betting_turn
    repair_betting_turn(texas_holdem_game)

    # ==================================================
    # Make sure an NPC turn is always scheduled
    #
    # With rotating blinds, a new hand or street can
    # begin directly on an NPC rather than the player.
    # ==================================================

    if (
            not texas_holdem_game.hand_complete
            and texas_holdem_game.current_actor not in (
            0,
            -1
    )
            and state.texas_holdem_next_npc_action_at == 0
            and not texas_holdem_game.is_betting_round_complete()
    ):
        state.texas_holdem_next_npc_action_at = (
                now
                + get_holdem_npc_delay()
        )

    # ==================================================
    # Cancel pending auto-deal if user turns it off
    # ==================================================

    if not is_holdem_auto_deal_enabled():
        state.texas_holdem_next_hand_at = 0

    # ==================================================
    # Delayed winning-hand sound
    # ==================================================

    if (
            state.texas_holdem_hand_win_sound_at > 0
            and now
            >= state.texas_holdem_hand_win_sound_at
    ):
        sounds.audio.play_sound(
            "poker_hand_win"
        )

        state.texas_holdem_hand_win_sound_at = 0

    process_texas_holdem_showdown()
    if getattr(texas_holdem_game, "recap_open", False):
        state.texas_holdem_next_hand_at = 0
        state.texas_holdem_session_end_at = 0

    # ==================================================
    if (getattr(texas_holdem_game, "playoff_period", None) is not None
            and texas_holdem_game.hand_complete
            and not getattr(texas_holdem_game, "recap_open", False)):
        hands, chips, opponents = poker_playoffs.settled_stacks(texas_holdem_game)
        if poker_playoffs.evaluate_attempt(hands, chips, opponents, round_number=texas_holdem_game.playoff_round,
                bust_rank=poker_playoffs.bust_rank_for_game(texas_holdem_game, chips, opponents)) is not None:
            state.texas_holdem_next_hand_at = 0
            if not state.texas_holdem_session_end_at:
                state.texas_holdem_session_end_at = pygame.time.get_ticks() + TEXAS_HOLDEM_SESSION_END_DELAY

    # Start next-hand countdown after showdown
    # ==================================================

    if (
            texas_holdem_game.hand_complete
            and texas_holdem_game.current_stage == "showdown"
            and state.texas_holdem_next_hand_at == 0
            and state.texas_holdem_session_end_at == 0
            and texas_holdem_game.player_stack > 0
            and not texas_holdem_game.player_busted
            and not texas_holdem_game.all_npcs_busted()
            and is_holdem_auto_deal_enabled()
            and not getattr(texas_holdem_game, "recap_open", False)
    ):
        state.texas_holdem_next_hand_at = (
                now
                + get_holdem_next_hand_delay()
        )

    # ==================================================
    # Run one scheduled NPC action
    # ==================================================

    if (
            state.texas_holdem_next_npc_action_at > 0
            and now >= state.texas_holdem_next_npc_action_at
            and not texas_holdem_game.hand_complete
    ):

        state.texas_holdem_next_npc_action_at = 0

        # Remember who is acting because
        # run_next_npc_action() advances current_actor.
        acting_actor = (
            texas_holdem_game.current_actor
        )

        action_success = (
            texas_holdem_game
            .run_next_npc_action()
        )

        if (
                action_success
                and acting_actor > 0
        ):
            acting_npc_index = (
                    acting_actor - 1
            )

            # ------------------------------------------
            # Action sound
            # ------------------------------------------

            play_texas_holdem_npc_action_sound(
                acting_npc_index
            )

            # ------------------------------------------
            # Personality chat
            # ------------------------------------------

            post_texas_holdem_chat(
                generate_npc_action_chat(
                    texas_holdem_game,
                    acting_npc_index
                ),
                trigger=holdem_chat.get_action_type(texas_holdem_game, acting_npc_index)
            )

        # ------------------------------------------
        # Another NPC still needs to act
        # ------------------------------------------

        if (
                not texas_holdem_game
                        .is_betting_round_complete()
                and texas_holdem_game.current_actor != 0
        ):
            state.texas_holdem_next_npc_action_at = (
                    now
                    + get_holdem_npc_delay()
            )

    # ==================================================
    # Betting round has finished
    #
    # Schedule street advance ONCE.
    # This check happens every frame, so we cannot
    # get stuck after the final NPC acts.
    # ==================================================

    if (
            not texas_holdem_game.hand_complete
            and texas_holdem_game
            .is_betting_round_complete()
            and state.texas_holdem_round_advance_at == 0
    ):
        state.texas_holdem_round_advance_at = (
                now
                + get_holdem_street_delay()
        )

        # Nobody is actively taking a turn now.
        texas_holdem_game.current_actor = -1

    # ==================================================
    # Advance to flop / turn / river / showdown
    # ==================================================

    if (
            state.texas_holdem_round_advance_at > 0
            and now >= state.texas_holdem_round_advance_at
    ):

        state.texas_holdem_round_advance_at = 0

        previous_stage = (
            texas_holdem_game.current_stage
        )

        advanced = (
            texas_holdem_game
            .advance_after_betting_round()
        )

        new_stage = (
            texas_holdem_game.current_stage
        )

        # ==================================================
        # Flop / Turn / River card sound
        # ==================================================

        if (
                advanced
                and new_stage
                in (
                "flop",
                "turn",
                "river",
        )
                and new_stage
                != previous_stage
        ):
            play_texas_holdem_street_sound()

        # ==================================================
        # If the player is all-in, the new street may
        # begin directly with an NPC.
        # ==================================================

        if (
                advanced
                and not texas_holdem_game.hand_complete
                and texas_holdem_game.current_actor != 0
        ):
            schedule_texas_holdem_npc_action()

    # ==================================================
    # Automatically start next hand
    # ==================================================

    if (
            state.texas_holdem_next_hand_at > 0
            and now >= state.texas_holdem_next_hand_at
    ):
        state.texas_holdem_next_hand_at = 0

        texas_holdem_game.start_hand()

    # ==================================================
    # Poker session finished
    # ==================================================

    if (
            state.texas_holdem_session_end_at > 0
            and now >= state.texas_holdem_session_end_at
    ):
        state.texas_holdem_session_end_at = 0

        state.texas_holdem_next_hand_at = 0
        state.texas_holdem_next_npc_action_at = 0
        state.texas_holdem_round_advance_at = 0

        finish_texas_holdem_session()
