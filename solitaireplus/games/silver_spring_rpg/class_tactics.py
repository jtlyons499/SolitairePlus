"""Encounter-local class identities; no persistent character mutations."""
from dataclasses import dataclass

COMBOS = {
    "mage": ("Silver Staff", "Evil Red Magic Bolt", 3),
    "rogue": ("Stinky Bomb", "Silver Dagger", 3),
    "thief": ("Pocket Sand", "Rusty Blade", 3),
    "dandy": ("Dandy Dance", "Snide Quip", 4),
}

@dataclass
class ClassTactics:
    name: str
    primed_turn: int = -1

    def __post_init__(self):
        self.name = str(self.name).lower()

    def gain(self, action):
        if action == "d":
            return 4 if self.name == "knight" else 3
        if action in ("a", "z", "p"):
            return 3 if self.name == "dandy" and action == "p" else 2
        return 0

    def armor(self, effective, base):
        # Scale passive armor only; temporary armor buffs retain their full value.
        return max(0, effective - max(0, base) * 2 // 5) if self.name == "knight" else effective

    def bonus(self, ability, turn, opening=False):
        combo = COMBOS.get(self.name)
        result = combo[2] if combo and ability == combo[1] and turn == self.primed_turn + 1 and self.primed_turn >= 1 else 0
        return result + (2 if self.name == "knight" and opening else 0)

    def commit(self, ability, turn):
        combo = COMBOS.get(self.name)
        self.primed_turn = turn if combo and ability == combo[0] else -1

    def protection(self, ability, damage):
        # Applied only to attacks targeting the player, during the setup turn.
        if (self.name, ability) == ("rogue", "Stinky Bomb"):
            return damage // 2
        if (self.name, ability) == ("thief", "Pocket Sand"):
            return max(0, damage - 3)
        if (self.name, ability) == ("dandy", "Dandy Dance"):
            return damage // 2
        return damage

    def hint(self, turn):
        combo = COMBOS.get(self.name)
        if combo and self.primed_turn >= 1 and turn == self.primed_turn + 1:
            return f"Combo: {combo[1]} +{combo[2]} damage"
        return ""

    def refund(self, ability):
        return 1 if self.name == "thief" and ability == "Spikey Ball on a Stick" else 0
