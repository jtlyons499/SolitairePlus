"""Encounter-local enemy decision policy. No persistent or hidden player intent."""
from dataclasses import dataclass
from .combat_intent import CombatIntent

PERSONALITIES = {
    'Ghost of Christmas Past': 'trickster', 'Parking Violation Paper': 'controller',
    'Yuppie': 'opportunist', 'Hostile Survivor': 'berserker',
    'Trash Can Blowing in the Wind': 'defender', 'Parking Meter': 'defender',
    'Green Ghoul': 'berserker', 'Brontus the Educated': 'trickster',
    'Turnstile Tommy': 'controller', 'Zombified Metro Cop': 'controller',
    'Impolite Politician': 'trickster', 'Cyborg Lincoln': 'defender',
    'Vampire Stocker': 'opportunist', 'Pharm Tech': 'controller',
    'Shampoo Bottle': 'trickster', 'Impatient Pharmacist': 'opportunist',
    'Biker Dude': 'berserker', 'Sheldon the Skeleton': 'trickster',
    'Mop and Bucket': 'controller', 'Jukebox Julie': 'defender',
    'Meter Maestro': 'controller', 'The Purple Line': 'trickster',
    'Blackbeard, the Meter Pirate': 'opportunist', 'The System': 'controller',
    'Meter Lord': 'balanced',
}


def personality(name):
    return PERSONALITIES.get(name.removeprefix('Tiny ').removesuffix(' Boss'), 'balanced')


def kind(action):
    return (action.get('kind') or 'attack').lower()


def redundant(action, effects):
    # Enemy-cast modifiers target the player in the current combat engine.
    keys = {('usr_' + k[6:] if k.startswith('enemy_') else k): v
            for k, v in action.get('effect', {}).items() if k.endswith('_mod')}
    if not keys:
        return False
    active = [e.get('mods', {}) for e in effects
              if e.get('to_user') and e.get('remaining', 0) > 0]
    return all(any(k in mods and (mods[k] <= v if v < 0 else mods[k] >= v)
                   for mods in active) for k, v in keys.items())


@dataclass
class EnemyBrain:
    style: str
    last_name: str = ''
    last_heavy: int = 0
    last_turn: int = 0
    cached: CombatIntent | None = None

    def select(self, enemy, effects, player, effective, turn, rng):
        if self.cached is not None and self.last_turn == turn:
            return self.cached
        hp_fraction = enemy['HP'] / max(1, enemy.get('MAX_HP', enemy['HP']))
        player_fraction = player['hp'] / max(1, player.get('max_hp', player['hp']))
        interval = {'berserker': 2 if hp_fraction <= .5 else 3,
                    'defender': 4, 'trickster': 4, 'controller': 3,
                    'opportunist': 2 if player_fraction <= .35 else 4}.get(self.style, 3)
        heavy_due = turn >= interval and turn - self.last_heavy >= interval
        actions = enemy['abilities']
        weights = []
        for i, action in enumerate(actions):
            k = kind(action)
            w = max(0., float(enemy['ai_weights'][i])) if i < len(enemy['ai_weights']) else 1.
            if action.get('name') == self.last_name:
                w *= .65
            if k == 'attack':
                w *= 1 + .04 * max(0, effective.get(action.get('stat'), 0))
                if self.style == 'berserker' and hp_fraction <= .5: w *= 1.6
                if self.style == 'opportunist' and player_fraction <= .35: w *= 1.5
                if heavy_due: w *= 1.5
                if redundant(action, effects): w *= .8
            elif k == 'heal':
                w *= 0 if hp_fraction >= .9 else 3 if hp_fraction <= .4 else .6
            elif redundant(action, effects):
                w *= .12
            elif action.get('effect') and self.style in ('controller', 'trickster', 'defender'):
                w *= 1.5
            weights.append(w)
        if not actions:
            chosen = None
        elif sum(weights) <= 0:
            chosen = next((a for a in actions if kind(a) == 'attack'), None)
        else:
            chosen = rng.choices(actions, weights=weights, k=1)[0]
        heavy = bool(chosen and kind(chosen) == 'attack' and heavy_due)
        if heavy: self.last_heavy = turn
        self.last_name = chosen.get('name', '') if chosen else ''
        self.last_turn = turn
        self.cached = CombatIntent.select(chosen, turn, heavy=heavy)
        return self.cached
