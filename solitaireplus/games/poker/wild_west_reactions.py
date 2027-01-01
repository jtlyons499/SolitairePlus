"""Wild West table reactions to player etiquette, independent of career data.

Each outlaw has a stable disposition. Responses depend on the actual action
outcome, not a random roll on every rendered frame.
"""
from __future__ import annotations
from dataclasses import dataclass


@dataclass(frozen=True)
class Disposition:
    name: str
    suspicion: float
    forgiveness: float
    aggression: float


DISPOSITIONS = {
    "ww_buck": Disposition("Proud", 1.2, 0.8, 1.3),
    "ww_clara": Disposition("Patient", 0.5, 1.5, 0.3),
    "ww_silas": Disposition("Volatile", 1.7, 0.4, 1.8),
    "ww_elias": Disposition("Calculating", 1.0, 1.0, 0.7),
}


def npc_record(table, npc_id):
    return next((row for row in getattr(table.engine,'npcs',())
                 if isinstance(row,dict) and row.get('id')==npc_id), {})


def disposition_for(table, npc_id):
    row = npc_record(table,npc_id)
    if 'disposition' in row:
        return Disposition(row['disposition'],row['suspicion'],row['forgiveness'],row['aggression'])
    return DISPOSITIONS.get(npc_id,Disposition('Neutral',1,1,1))


def record_player_etiquette(table, command: str, accepted: bool, message: str) -> list[str]:
    """Update each NPC's distrust after a genuine decision.

    All registered blunders trigger responses; old direct reaction call sites
    still apply their own distrust, while 16.5's rules avoid double-counting.
    """
    social = table.controller.social
    if not accepted and not message.startswith(("Illegal check!", "Illegal call!", "Illegal wager!")):
        return []
    from solitaireplus.games.poker.wild_west_progression import boosts_for
    responses = []
    for npc_id in table.controller.npc_ids:
        outlaw = social.participants[npc_id]
        if not outlaw.alive:
            continue
        temperament = disposition_for(table,npc_id)
        if not accepted:
            # The new rules include 'BLUNDER:' and already modified distrust.
            # Legacy callers invoke this helper directly, so preserve their
            # previous adjustment without double-counting the integrated path.
            if 'BLUNDER:' not in message:
                outlaw.adjust_distrust(table.controller.player_id,
                                       boosts_for(table).blunder(max(1, round(8 * temperament.suspicion))))
            if temperament.suspicion >= 1.2:
                responses.append(f"{temperament.name} opponent glares at your blunder.")
        else:
            outlaw.adjust_distrust(table.controller.player_id,
                                   -max(1, round(temperament.forgiveness)))
    return responses


def opponent_distrust(table) -> tuple[tuple[str, int, str], ...]:
    social = table.controller.social
    return tuple((
        npc_id,
        social.participants[npc_id].distrust.get(table.controller.player_id, 50),
        disposition_for(table,npc_id).name,
    ) for npc_id in table.controller.npc_ids)
