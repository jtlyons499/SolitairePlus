"""First Wild West Hold'em social consequences (session-only).

A failed *check* facing a bet is a genuine etiquette mistake. Other failed
commands and out-of-turn keys do not count. Successful poker decisions build
trust slowly; no career save, ratings, or cash are accessed here.
"""
from __future__ import annotations

MISTAKE_PENALTY = 16
TENSION_PENALTY = 7
TRUST_PENALTY = -5
VALID_ACTION_TRUST_BONUS = 2
VALID_ACTION_TENSION_DELTA = -1


def resolve_player_action(table, command, amount=0, *, player_turn=True):
    """Perform an actual poker action and apply Wild West-only consequences.

    Returns (accepted, message). Invalid checks while facing a bet add mistakes.
    An invalid check while no bet is due, or any action off-turn, is NOT punished.
    """
    engine = table.engine
    social = table.controller.social
    outlaw = social.participants[table.controller.player_id]
    if not player_turn or not engine.can_player_act_now():
        return False, "Wait for your turn."
    actions = {
        "fold": engine.player_fold, "check": engine.player_check,
        "call": engine.player_call,
    }
    if command not in ("fold", "check", "call", "bet", "raise"):
        return False, "Unknown poker action."
    if command in ("bet", "raise"):
        try:
            amount = int(amount)
        except (TypeError, ValueError):
            return False, "Enter a valid wager amount."
        if amount <= 0:
            from solitaireplus.games.poker.wild_west_165_rules import register_blunder
            return False, 'Illegal wager! ' + register_blunder(table, command)
    facing_bet = engine.get_player_amount_to_call() > 0
    if command == "bet":
        accepted = engine.player_bet(amount)
    elif command == "raise":
        accepted = engine.player_raise(amount)
    else:
        accepted = actions[command]()
    if not accepted:
        from solitaireplus.games.poker.wild_west_165_rules import register_blunder
        if command == 'check' and facing_bet:
            return False, 'Illegal check! ' + register_blunder(table, 'check')
        if command == 'call' and not facing_bet:
            return False, 'Illegal call! ' + register_blunder(table, 'call')
        if command in ('bet', 'raise'):
            return False, 'Illegal wager! ' + register_blunder(table, command)
        return False, f"{command.upper()} isn't legal right now (no penalty)."
    # One honest completed action can build social credibility; this is small,
    # capped by Outlaw.adjust_trust, and resets with a new Wild West run.
    outlaw.adjust_trust(VALID_ACTION_TRUST_BONUS)
    social.adjust_tension(VALID_ACTION_TENSION_DELTA)
    return True, f"{command.upper()} accepted. Trust +{VALID_ACTION_TRUST_BONUS}."


def player_mistake_warning(table):
    """Warning only: lethal confrontations arrive in a later batch."""
    mistakes = table.controller.social.participants[table.controller.player_id].mistakes
    if mistakes >= 100:
        return "DANGER: Your blunders may provoke a revolver duel."
    if mistakes >= 75:
        return "WARNING: the table is watching your every move."
    return ""


def crossed_blunder_thresholds(before, after):
    """Re-arm each warning only when the meter has fallen below its threshold."""
    return tuple(t for t in (75,100) if before<t<=after)
