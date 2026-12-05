"""Turn-local enemy intentions and defensive damage calculations."""
from dataclasses import dataclass
from copy import deepcopy
import math

@dataclass(frozen=True)
class CombatIntent:
    action: dict | None
    heavy: bool = False

    @classmethod
    def select(cls, action, turn, *, heavy=None):
        action = deepcopy(action)
        heavy = bool(action and (action.get('kind') or 'attack').lower() == 'attack' and (turn % 3 == 0 if heavy is None else heavy))
        return cls(action, heavy)

    @property
    def label(self):
        if not self.action:
            return 'Hesitate'
        kind = (self.action.get('kind') or 'attack').lower()
        category = 'HEAVY' if self.heavy else {'attack':'Attack','heal':'Heal'}.get(kind,'Support')
        return f"{category}: {self.action.get('name', 'Unknown')}"


def incoming_damage(raw, armor, level, *, heavy=False, guarded=False):
    # Preserve normal unguarded hits, including the original minimum and cap.
    if heavy:
        raw = math.ceil(raw * 1.6)
    cap = max(5, level * 5)
    if heavy:
        cap = math.ceil(cap * 1.5)
    damage = min(cap, max(1, int(max(1, raw - armor) * .85)))
    # Apply guard after the cap so it always mitigates high damage.
    return math.floor(damage * .35) if guarded else damage


def opening_damage(damage, opening):
    return damage + 2 if opening else damage
