"""Explicit Career action-event token; no dependence on the standalone mode flag."""
from dataclasses import dataclass

CHALLENGE_ID = "wild_west_holdem"
from solitaireplus.games.dead_mans_hand.difficulty import payout

WIN_CASH = payout("Easy", True)
LOSS_CASH = payout("Easy", False)


@dataclass
class CareerEvent:
    slot: object
    date: tuple
    resolved: bool = False


def date_key(state):
    return state.career_year, state.career_month, state.career_day_of_month


def current_entry(state):
    return next((e for e in state.career_current_schedule
                 if isinstance(e,dict) and e.get("day_number")==state.career_day_of_month), None)


def create_token(state):
    entry=current_entry(state)
    if getattr(state,"free_play_snapshot",None) is not None:
        raise ValueError("Career entry is unavailable during Free Play")
    if not entry or entry.get("challenge_id")!=CHALLENGE_ID or entry.get("completed") or entry.get("wild_west_resolved"):
        raise ValueError("No available Wild West Career event")
    return CareerEvent(state.current_profile_slot,date_key(state))


def settle(state, token, started, won, *, observe, advance, reset):
    """Settle exactly once for the matching active profile/day; no pre-run penalty."""
    if token.resolved or token.slot!=state.current_profile_slot or token.date!=date_key(state):
        return False
    entry=current_entry(state)
    if not entry or entry.get("challenge_id")!=CHALLENGE_ID or entry.get("completed") or entry.get("wild_west_resolved"):
        return False
    if not started:
        token.resolved=True
        reset()
        return False
    token.resolved=True
    entry["wild_west_resolved"]=True
    observe(state)
    state.career_cash += WIN_CASH if won else LOSS_CASH
    observe(state,"Wild West Hold'em")
    reset()
    advance(completed=bool(won))
    return True


def forfeit_interrupted(state, observe):
    """Skipping an interrupted attempt has the same loss as abandoning it."""
    entry=current_entry(state)
    if not entry or entry.get("challenge_id")!=CHALLENGE_ID or not entry.get("wild_west_attempt") or entry.get("wild_west_resolved"):
        return False
    entry["wild_west_resolved"]=True
    observe(state)
    state.career_cash+=LOSS_CASH
    observe(state,"Wild West Hold'em")
    return True


def mark_attempt(state, token, save):
    entry=current_entry(state)
    if (not entry or token.resolved or token.slot!=state.current_profile_slot
            or token.date!=date_key(state) or entry.get("challenge_id")!=CHALLENGE_ID
            or entry.get("completed") or entry.get("wild_west_resolved")
            or entry.get("wild_west_attempt") or state.career_cash < abs(LOSS_CASH)):
        return False
    entry["wild_west_attempt"]=True
    try:
        if save():
            return True
    except OSError:
        pass
    entry.pop("wild_west_attempt",None)
    return False


def begin_attempt(token):
    from solitaireplus.app import state
    from solitaireplus.career import career_saving
    return mark_attempt(state,token,lambda: state.guest_mode or career_saving.auto_save_career(accept_recovery=True))


def start():
    from solitaireplus.app import state
    from solitaireplus.games.poker import wild_west_screen
    try:
        token=create_token(state)
    except ValueError:
        import pygame
        from solitaireplus.career import hub_screen,calendar
        calendar.reset_career_hub_runtime()
        hub_screen.career_hub_controls.show_message("Wild West event is no longer available.",pygame.time.get_ticks())
        return False
    state.current_game_mode="career"
    if current_entry(state).get("wild_west_attempt"):
        # A prior run was not settled (e.g. application closed mid-run).
        return finish(token,True,False)
    return wild_west_screen.start(career_event=token)


def finish(token, started, won):
    from solitaireplus.app import state, state_names
    from solitaireplus.career import calendar, correspondence
    try:
        settled=settle(state,token,started,won,observe=correspondence.observe_cash,
                       advance=calendar.advance_career_day,reset=calendar.reset_career_hub_runtime)
    except OSError:
        # Mirror existing Career save-recovery behavior; never settle twice in memory.
        from solitaireplus.career import hub_screen
        import pygame
        hub_screen.career_hub_controls.show_message("Wild West result settled in memory. Save again before quitting.",pygame.time.get_ticks(),duration=8000)
        settled=token.resolved
    state.current_state=state_names.STATE_CAREER_HUB
    return settled
