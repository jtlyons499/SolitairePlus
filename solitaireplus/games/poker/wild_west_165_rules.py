"""Wild West 16.5 rules: social blunders, fold pressure, hand declarations.

No pygame, career progression or save dependencies. Table-specific state is
held by the caller's SaloonRun; normal Texas Hold'em is never altered.
"""
from __future__ import annotations
from dataclasses import dataclass

# Same order as the single source of truth used by the poker evaluator.
HAND_RANKS = (
    'High Card', 'One Pair', 'Two Pair', 'Three of a Kind', 'Straight',
    'Flush', 'Full House', 'Four of a Kind', 'Straight Flush',
)


def register_blunder(table, kind: str, *, intensity: int | None = None) -> str:
    from solitaireplus.games.poker.wild_west_reactions import disposition_for, npc_record
    social = table.controller.social
    player = social.participants[table.controller.player_id]
    penalties = {
        'check': (16, -5, 7),
        'call': (12, -4, 6),
        'bet': (13, -4, 7),
        'raise': (13, -4, 7),
        'declaration': (19, -7, 10),
    }
    if kind not in penalties:
        raise ValueError(f'Unsupported blunder: {kind}')
    blunder, trust, tension = penalties[kind]
    if intensity is not None:
        blunder = min(36, blunder + min(12, max(0, int(intensity)) * 3))
    from solitaireplus.games.poker.wild_west_progression import boosts_for
    boost=boosts_for(table)
    blunder,trust,tension=map(boost.blunder,(blunder,trust,tension))
    player.adjust_mistakes(blunder)
    player.adjust_trust(trust)
    social.adjust_tension(tension)
    for npc_id in table.controller.npc_ids:
        npc = social.participants[npc_id]
        if npc.alive:
            personality = disposition_for(table,npc_id)
            suspicion = personality.suspicion if personality else 1.0
            npc.adjust_distrust(table.controller.player_id, max(1, round(blunder * suspicion / 2.3)))
    return f'BLUNDER: {kind.upper()}! +{blunder} blunders, {trust} trust, +{tension} tension.'


def register_fold(table, fold_streak: int) -> str | None:
    """Penalize habitually surrendering, once per fold, with personality weighting."""
    if fold_streak < 4:
        return None
    from solitaireplus.games.poker.wild_west_reactions import disposition_for, npc_record
    social = table.controller.social
    player = social.participants[table.controller.player_id]
    penalty = 2 if fold_streak < 6 else (4 if fold_streak < 8 else 6)
    player.adjust_trust(-penalty)
    social.adjust_tension(max(2, penalty))
    for npc_id in table.controller.npc_ids:
        npc = social.participants[npc_id]
        if not npc.alive:
            continue
        temperament = disposition_for(table,npc_id)
        impatience = (temperament.aggression if temperament else 1)
        npc.adjust_distrust(table.controller.player_id, max(1, round(penalty * impatience)))
    from solitaireplus.games.poker.wild_west_dialogue import dialogue_message
    if fold_streak < 6:
        return dialogue_message('blunders', 'fold_4', 'They are tired of watching you fold.')
    if fold_streak < 8:
        return dialogue_message('blunders', 'fold_6', 'The outlaws are losing patience with your constant folding.')
    return dialogue_message('blunders', 'fold_8', 'The table openly mocks your refusal to play.')


def hand_rank(game) -> int | None:
    """Compute the objective best five-card hand; used only *after* declaration."""
    if len(game.player_hand) + len(game.community_cards) < 5:
        return None
    result = game.evaluate_best_hand(game.player_hand + game.community_cards)
    return int(result[0][0]) if result else None


def declare_hand(table, chosen: int) -> tuple[bool, str]:
    if chosen not in range(len(HAND_RANKS)):
        raise ValueError('Unknown hand declaration')
    actual = hand_rank(table.engine)
    if actual is None:
        raise ValueError('Not enough cards to declare a hand')
    if actual == chosen:
        player = table.controller.social.participants[table.controller.player_id]
        player.adjust_trust(3)
        table.controller.social.adjust_tension(-2)
        return True, 'Correct hand declaration.'
    consequence = register_blunder(table, 'declaration', intensity=abs(actual - chosen))
    return False, f'{consequence} Your hand was {HAND_RANKS[actual]}.'


def should_npc_draw(table, npc_id: str, hand: int, last_draw_hand: int, notoriety: int = 0) -> bool:
    """Deterministic social threshold and hand cooldown, not a per-frame random roll."""
    if hand == last_draw_hand:
        return False
    social = table.controller.social
    npc = social.participants[npc_id]
    if not npc.alive:
        return False
    from solitaireplus.games.poker.wild_west_reactions import disposition_for, npc_record
    temperament = disposition_for(table,npc_id)
    aggression = temperament.aggression if temperament else 1.0
    player = social.participants[table.controller.player_id]
    distrust = npc.distrust.get(table.controller.player_id, 50)
    record = npc_record(table,npc_id)
    threshold = round(87 - aggression * 11 - (record.get('impulsiveness',1)-1)*6 - (record.get('courage',1)-1)*4) - min(8, notoriety // 12)
    memory = table.controller.psychology.state(npc_id)
    if memory.truce:
        return False
    threshold = max(50,min(99,threshold + memory.fear//8 - memory.grudge//10))
    # Strong notoriety can also provoke a previously quiet outlaw; only
    # evaluate between cooldowns so shootouts cannot cascade.
    return (social.tension >= 66 and (player.mistakes >= 60 or notoriety >= 75)
            and distrust >= threshold)


def hostility_modifier(table, npc_id: str) -> float:
    """Scale the *existing* NPC poker style's aggression in the 0.65..1.4 band."""
    social = table.controller.social
    distrust = social.participants[npc_id].distrust.get(table.controller.player_id, 50)
    return max(.65, min(1.4, 1.0 + (distrust - 50) / 180 + (social.tension - 50) / 400))


def eliminate_gunned_npc(table, index: int, *, cause="gunned", killer=None) -> str:
    """Fold and permanently eliminate a shot NPC without wiping pot contributions.

    The seat and its prior bets remain in the shared poker engine, preserving
    pot accounting; zero stack and busted flag prevent future deals or turns.
    """
    game = table.engine
    if not 0 <= index < len(table.controller.npc_ids):
        raise IndexError('Invalid opponent seat')
    npc_id = table.controller.npc_ids[index]
    if game.npc_busted[index]:
        raise ValueError('That outlaw has already left the table')
    if cause not in ('gunned','departed'):
        raise ValueError('Unknown elimination cause')
    table.controller.npc_fates[npc_id] = {'cause':cause,'killer':killer}
    table.controller.social.eliminate(npc_id)
    game.npc_folded[index] = True
    game.npc_has_acted[index] = True
    game.npc_stacks[index] = 0
    game.npc_busted[index] = True
    game.npc_all_in[index] = False
    if game.current_actor == index + 1 and not game.hand_complete:
        game.advance_to_next_actor()
    return npc_id
