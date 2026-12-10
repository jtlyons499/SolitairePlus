"""Private heads-up poker: table chips have no independent career cash value."""
from solitaireplus.career import duels


def result(game):
    if not getattr(game, "hand_complete", False): return "forfeit"
    if game.player_busted: return "lost"
    if game.all_npcs_busted(): return "won"
    return "forfeit"


def finish(state, game, game_key, reset_timers, save):
    from solitaireplus.app import state_names
    from solitaireplus.career import hub_screen
    import pygame
    key = game.duel_id
    outcome = result(game)
    message = next((m for m in state.career_inbox if m.get("id") == key), {})
    wager = message.get("wager", 0)
    npc = game.npcs[0] if game.npcs else {}
    settled = duels.settle(state, key, npc, outcome)
    game.duel_id = None
    setattr(state, game_key + "_buy_in_active", False)
    reset_timers(game_key)
    state.career_event_has_activity = False
    state.career_event_entry = None
    state.current_game_mode = "career"
    state.current_state = state_names.STATE_CAREER_HUB
    if settled:
        from solitaireplus.career import career_saving
        saved = career_saving.save_duel_progress(save)
        text = f"Private duel: {outcome}. Net cash: {'+' if outcome == 'won' else '-'}${wager:,}."
        if not saved: text += " Save again before quitting."
        hub_screen.career_hub_controls.show_message(text, pygame.time.get_ticks(), duration=5000)
    return settled
