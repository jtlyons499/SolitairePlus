"""Wild West 16.6 gunfight psychology, consent to defend, and ammunition.

Session-local logic with no pygame, file, career, or save dependencies.
"""
from __future__ import annotations
from dataclasses import dataclass, field

from solitaireplus.games.poker.wild_west import clamp
from solitaireplus.games.poker.wild_west_reactions import disposition_for, npc_record

PERSONAL_DUEL_THRESHOLD = 100
AMMO_CAPACITY = 6


@dataclass
class GunfightReputation:
    personal_tension: dict[str, int] = field(default_factory=dict)
    notoriety: int = 0
    rounds: int = AMMO_CAPACITY
    recover_until_hand: int = 0
    confrontations_won: int = 0
    aggressive_kills: int = 0

    def initialize(self, table):
        player_id = table.controller.player_id
        social = table.controller.social
        for npc_id in table.controller.npc_ids:
            distrust = social.participants[npc_id].distrust.get(player_id, 50)
            self.personal_tension[npc_id] = clamp(20 + distrust - 50)

    def tension_with(self, npc_id):
        return clamp(self.personal_tension.get(npc_id, 20))

    def change_tension(self, npc_id, amount):
        self.personal_tension[npc_id] = clamp(self.tension_with(npc_id) + amount)
        return self.personal_tension[npc_id]

    def add_notoriety(self, amount):
        self.notoriety = clamp(self.notoriety + amount)
        return self.notoriety

    def after_chat(self, npc_id, action_key, category, distrust_delta):
        if category == 'threat':
            value = max(14, round(distrust_delta * 1.3))
            self.change_tension(npc_id, value)
            self.add_notoriety(2 if action_key == 'revolver' else 1)
        elif category in ('bluff', 'pressure'):
            self.change_tension(npc_id, max(4, round(distrust_delta * .8)))
        elif category in ('friendly', 'polite'):
            self.change_tension(npc_id, min(0, round(distrust_delta)) if action_key=='whiskey' else min(-4, round(distrust_delta)))

    def after_blunder(self, table):
        for npc_id in table.controller.npc_ids:
            if table.controller.social.participants[npc_id].alive:
                from solitaireplus.games.poker.wild_west_progression import boosts_for
                self.change_tension(npc_id, boosts_for(table).blunder(7))

    def after_fold_pressure(self, table, fold_streak):
        if fold_streak < 4:
            return
        for npc_id in table.controller.npc_ids:
            if table.controller.social.participants[npc_id].alive:
                personality = disposition_for(table,npc_id)
                aggression = personality.aggression if personality else 1
                self.change_tension(npc_id, max(1, round(aggression * 3)))

    def can_confront(self, hand):
        return int(hand) > self.recover_until_hand

    def start(self, hand, *, aggressor, unprovoked):
        if not self.can_confront(hand):
            raise ValueError('Still recovering from the last confrontation')
        self.add_notoriety(25 if unprovoked else (8 if aggressor == 'player' else 0))
        self.recover_until_hand = int(hand) + 1

    def register_kill(self, table, npc_id, aggressor):
        self.add_notoriety(20 if aggressor == 'player' else 3)
        if aggressor == 'player':
            self.aggressive_kills += 1
        self.change_tension(npc_id, 20)
        social = table.controller.social
        # Survivors react to witnessing a shooting, but do not automatically
        # start a sequence of solo retaliations.
        for other in table.controller.npc_ids:
            if other == npc_id or not social.participants[other].alive:
                continue
            temperament = disposition_for(table,other)
            suspicion = temperament.suspicion if temperament else 1
            social.participants[other].adjust_distrust(table.controller.player_id,
                                                         max(3, round((12 if aggressor == 'player' else 3) * suspicion)))
            self.change_tension(other, 12 if aggressor == 'player' else 3)

    def reload(self):
        if self.rounds >= AMMO_CAPACITY:
            return False
        self.rounds = AMMO_CAPACITY
        self.add_notoriety(3)
        return True


def armed_responder_indices(table, social_world, reputation, target_index, aggressor):
    """Deterministic participants, chosen ONCE when the confrontation starts.

    A personally provoked 100/100 duel or NPC-initiated attack stays one-on-one.
    An unprovoked attack is opposed by every surviving outlaw except those
    with exceptionally deep loyalty to the player, or a fierce grudge against
    the target and no particular distrust of the player.
    """
    game = table.engine
    ids = table.controller.npc_ids
    if not 0 <= target_index < len(ids) or game.npc_busted[target_index]:
        return [], False
    target_id = ids[target_index]
    unprovoked = aggressor == 'player' and reputation.tension_with(target_id) < PERSONAL_DUEL_THRESHOLD
    if not unprovoked:
        return [target_index], False
    player_id = table.controller.player_id
    trust = table.controller.social.participants[player_id].trust
    responders = [target_index]
    for index, npc_id in enumerate(ids):
        if index == target_index or game.npc_busted[index]:
            continue
        npc = table.controller.social.participants[npc_id]
        if not npc.alive:
            continue
        distrust = npc.distrust.get(player_id, 50)
        loyal_to_player = (distrust <= 15 and trust >= 75) or (distrust <= 30 and trust >= 60
                            and (table.controller.psychology.state(npc_id).goodwill >= 35 or table.controller.psychology.state(npc_id).support_count >= 3)
                            and table.controller.psychology.state(npc_id).grudge < 20)
        hates_target = social_world.relationship(npc_id, target_id) <= 18 and distrust <= 55
        if not (loyal_to_player or hates_target or npc_record(table,npc_id).get('courage',1)<.35):
            responders.append(index)
    return responders, True
