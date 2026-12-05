"""Encounter-local resource economy and cooldowns."""
from dataclasses import dataclass, field

RESOURCE_NAMES = {"knight": "Resolve", "mage": "Mana", "rogue": "Furtivity", "thief": "Tricks", "dandy": "Flair"}

def resource_name(name):
    return RESOURCE_NAMES.get(str(name).lower(), "Focus")

@dataclass
class CombatResources:
    value: int = 4
    maximum: int = 10
    ready_at: dict = field(default_factory=dict)

    def available(self, key, cost, turn):
        return self.value >= cost and turn >= self.ready_at.get(key, 0)

    def label(self, key, cost, turn):
        remaining = max(0, self.ready_at.get(key, 0) - turn)
        if remaining:
            return f"CD {remaining}T"
        return f"{cost} SP" if self.value >= cost else f"Need {cost} SP"

    def spend(self, key, cost, cooldown, turn):
        if not self.available(key, cost, turn):
            return False
        self.value -= cost
        self.ready_at[key] = turn + cooldown + 1
        return True

    def gain(self, amount):
        self.value = min(self.maximum, self.value + amount)

    def snapshot(self):
        return {"value": self.value, "max": self.maximum}


def weapon_terms(weapon):
    if weapon.get("kind") == "support":
        return (3, 2)
    return (2, 1)
